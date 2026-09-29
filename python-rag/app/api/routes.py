from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field

from app.auth.context import ServiceContext
from app.auth.service_jwt import ServiceAuthError, ServiceJwtValidator

router = APIRouter(prefix="/rag")


class DocumentRequest(BaseModel):
    task_id: int
    knowledge_base_id: int
    document_id: int
    document_version: int = Field(ge=1)
    object_access_token: str = Field(min_length=1)


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=20_000)
    top_k: int = Field(default=10, ge=1, le=50)


class ChatRequest(RetrieveRequest):
    stream: bool = False


def _context(request: Request, required_scope: str, authorization: str | None, request_id: str | None) -> ServiceContext:
    if not authorization or not authorization.startswith("Bearer "):
        raise ServiceAuthError("Bearer service token is required")
    if not request_id:
        raise ServiceAuthError("X-Request-Id is required")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise ServiceAuthError("Bearer service token is required")
    validator = cast(ServiceJwtValidator | None, request.app.state.jwt_validator)
    if validator is None:
        raise ServiceAuthError("JWT_SECRET must be configured for the Python service")
    context = validator.validate(token, request_id, required_scope)
    tenant_header = request.headers.get("X-Tenant-Id")
    user_header = request.headers.get("X-User-Id")
    if tenant_header is not None and tenant_header != str(context.tenant_id):
        raise ServiceAuthError("X-Tenant-Id does not match the token")
    if user_header is not None and user_header != str(context.user_id):
        raise ServiceAuthError("X-User-Id does not match the token")
    return context


def service_context(required_scope: str) -> Callable[..., ServiceContext]:
    def dependency(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
        request_id: Annotated[str | None, Header(alias="X-Request-Id")] = None,
    ) -> ServiceContext:
        return _context(request, required_scope, authorization, request_id)

    return dependency


documents_context = service_context("rag:documents")
retrieve_context = service_context("rag:retrieve")
chat_context = service_context("rag:chat")


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED)
def process_document(
    payload: DocumentRequest,
    request: Request,
    context: Annotated[ServiceContext, Depends(documents_context)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, object]:
    if not idempotency_key or not 16 <= len(idempotency_key) <= 128:
        raise ServiceAuthError("Idempotency-Key must be 16-128 characters", code="INVALID_ARGUMENT")
    if not context.allows_kb(payload.knowledge_base_id):
        raise ServiceAuthError("knowledge base is outside the authorized scope", code="FORBIDDEN")
    key = (context.tenant_id, idempotency_key)
    acknowledgements: dict[tuple[int, str], dict[str, object]] = request.app.state.acknowledgements
    existing = acknowledgements.get(key)
    if existing is not None:
        return existing
    response = {"request_id": context.request_id, "task_id": payload.task_id, "accepted": True}
    acknowledgements[key] = response
    return response


@router.post("/retrieve")
def retrieve(
    payload: RetrieveRequest,
    context: Annotated[ServiceContext, Depends(retrieve_context)],
) -> dict[str, object]:
    return {
        "request_id": context.request_id,
        "candidates": [],
    }


@router.post("/chat")
def chat(
    payload: ChatRequest,
    context: Annotated[ServiceContext, Depends(chat_context)],
) -> dict[str, object]:
    return {
        "request_id": context.request_id,
        "answer": "无法从知识库确认",
        "citations": [],
        "refusal_reason": "NO_RELIABLE_EVIDENCE",
    }
