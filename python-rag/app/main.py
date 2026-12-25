import json
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Histogram,
    ProcessCollector,
    generate_latest,
)

from app.config import Settings
from app.engine import Engine
from app.models import ChatRequest, DocumentRequest, ReindexRequest, RetrieveRequest, ServiceContext
from app.objects import Objects
from app.security import BoundaryError, Tokens
from app.state import State
from app.worker import Worker


def create_app(
    settings: Settings | None = None,
    *,
    state: State | None = None,
    engine: Engine | None = None,
    objects: Objects | None = None,
    callback_client=None,
) -> FastAPI:
    settings = settings or Settings()
    state = state or State(settings.redis_url, settings.execution_encryption_key)
    engine = engine or Engine(settings)
    objects = objects or Objects(settings)
    tokens = Tokens(settings, state)
    worker = Worker(settings, state, engine, objects, tokens, callback_client)

    @asynccontextmanager
    async def lifespan(application):
        if settings.worker_enabled:
            worker.start()
        yield
        worker.close()
        objects.client.close()
        if engine.generator:
            engine.generator.close()
        engine.client.close()

    application = FastAPI(
        title="Agent Employee Python RAG Internal API", version="1.2.1", lifespan=lifespan
    )
    application.state.worker = worker
    application.state.engine = engine
    application.state.security_state = state
    registry = CollectorRegistry()
    ProcessCollector(registry=registry)
    latency = Histogram(
        "rag_request_seconds", "Internal request duration", ["path"], registry=registry
    )
    requests = Counter(
        "rag_requests_total", "Internal responses", ["path", "status"], registry=registry
    )

    @application.middleware("http")
    async def limits(request: Request, call_next):
        started = perf_counter()
        rid = request.headers.get("X-Request-Id", str(uuid4()))
        try:
            UUID(rid)
        except ValueError:
            rid = str(uuid4())
        # API payload includes signed URLs, so discard validation input and tracebacks.
        body = bytearray()
        async for block in request.stream():
            body.extend(block)
            if len(body) > 128 * 1024:
                break
        if len(body) > 128 * 1024:
            response = JSONResponse(
                status_code=413,
                content={
                    "request_id": rid,
                    "code": "INVALID_ARGUMENT",
                    "message": "request too large",
                    "data": None,
                },
            )
        else:
            request._body = bytes(body)
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - sanitize upstream failures at the HTTP boundary
                response = JSONResponse(
                    status_code=503,
                    content={
                        "request_id": rid,
                        "code": "TASK_FAILED",
                        "message": "RAG service unavailable",
                        "data": None,
                    },
                )
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        latency.labels(path).observe(perf_counter() - started)
        requests.labels(path, response.status_code).inc()
        response.headers["X-Request-Id"] = rid
        return response

    @application.exception_handler(BoundaryError)
    async def boundary_error(request: Request, exc: BoundaryError):
        return JSONResponse(
            status_code=exc.status,
            content={
                "request_id": request.headers.get("X-Request-Id", "unknown"),
                "code": exc.code,
                "message": exc.message,
                "data": None,
            },
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content={
                "request_id": request.headers.get("X-Request-Id", "unknown"),
                "code": "INVALID_ARGUMENT",
                "message": "invalid request parameters",
                "data": None,
            },
        )

    def authorized(scope: str):
        def dependency(request: Request) -> ServiceContext:
            value = request.headers.get("authorization", "")
            if not value.startswith("Bearer "):
                raise BoundaryError("AUTHENTICATION_FAILED", "service Bearer token required")
            return tokens.service(
                value[7:], request.headers.get("x-request-id", ""), scope, dict(request.headers)
            )

        return dependency

    def submit(payload, context: ServiceContext, request: Request):
        context.authorize(payload.knowledge_base_id)
        key = request.headers.get("Idempotency-Key", "")
        if not 16 <= len(key) <= 128:
            raise BoundaryError(
                "INVALID_ARGUMENT", "Idempotency-Key must be 16-128 characters", 400
            )
        data = payload.model_dump()
        if data.get("embedding_model_version") not in {None, engine.provider.model_name}:
            raise BoundaryError("INVALID_ARGUMENT", "unconfigured embedding model version", 400)
        grant = None
        if data.get("operation") != "DELETE":
            if not all(
                data.get(name)
                for name in ("document_id", "document_version", "object_access_token")
            ):
                raise BoundaryError(
                    "INVALID_ARGUMENT", "document version and object grant required", 400
                )
            document = DocumentRequest(**{key: data[key] for key in DocumentRequest.model_fields})
            verified = tokens.object_grant(document.object_access_token, context, document)
            objects.validate_url(verified)
            grant = verified.model_dump() | {
                "expiry": tokens.decode(
                    document.object_access_token, "object-storage", "object_access", 600
                )["exp"]
            }
            data["object_identity"] = {
                k: grant[k]
                for k in (
                    "object_key",
                    "content_sha256",
                    "visibility",
                    "user_id",
                    "department_id",
                    "filename",
                )
            }
        data.pop("object_access_token", None)
        return state.submit(context.model_dump(), data, grant, key, settings.task_ttl_seconds)

    @application.get("/health")
    def health():
        return {
            "status": "UP",
            "provider": settings.provider,
            "retrieval_provider": settings.provider,
            "llm_provider": settings.llm_provider,
        }

    @application.get("/metrics", dependencies=[Depends(authorized("rag:metrics"))])
    def metrics():
        return Response(generate_latest(registry), media_type="text/plain; version=0.0.4")

    @application.post("/rag/documents", status_code=202, operation_id="processDocument")
    def documents(
        payload: DocumentRequest,
        request: Request,
        context: ServiceContext = Depends(authorized("rag:documents")),
    ):
        return submit(payload, context, request)

    @application.post("/rag/reindex", status_code=202, operation_id="reindex")
    def reindex(
        payload: ReindexRequest,
        request: Request,
        context: ServiceContext = Depends(authorized("rag:reindex")),
    ):
        return submit(payload, context, request)

    @application.post("/rag/retrieve", operation_id="retrieve")
    def retrieve(
        payload: RetrieveRequest, context: ServiceContext = Depends(authorized("rag:retrieve"))
    ):
        started = perf_counter()
        nodes = engine.retrieve(context, payload.question, payload.top_k)
        return {
            "request_id": context.request_id,
            "candidates": [engine.citation(n) for n in nodes],
            "elapsed_ms": (perf_counter() - started) * 1000,
            "provider": settings.provider,
        }

    @application.post("/rag/chat", operation_id="ragChat")
    def chat(payload: ChatRequest, context: ServiceContext = Depends(authorized("rag:chat"))):
        result = engine.chat(context, payload.question, payload.top_k)
        if payload.stream:

            def events():
                # Fresh query stream, not task-event replay. Each event includes citations.
                yield "event: answer\ndata: " + json.dumps(result, ensure_ascii=False) + "\n\n"
                yield 'event: done\ndata: {"complete":true}\n\n'

            return StreamingResponse(events(), media_type="text/event-stream")
        return result

    return application


def app_factory() -> FastAPI:
    return create_app()
