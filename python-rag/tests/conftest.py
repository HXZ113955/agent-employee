import hashlib
from time import time
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import Engine
from app.main import create_app
from app.objects import Objects
from app.state import State

SERVICE = "j2p-test-key-0123456789012345678901234567890"
CALLBACK = "p2j-test-key-0123456789012345678901234567890"
USER = "user-test-key-012345678901234567890123456789"


def signed(claims: dict, secret: str = SERVICE, kid: str = "j2p-v1") -> str:
    now = int(time())
    return jwt.encode(
        {"iss": "java-api", "iat": now, "nbf": now, "exp": now + 60, "jti": str(uuid4())} | claims,
        secret,
        algorithm="HS256",
        headers={"kid": kid},
    )


def headers(
    tenant: int = 1,
    user: int = 2,
    kb_ids: list[int] | None = None,
    scope: str = "rag:retrieve",
    **claims,
) -> dict[str, str]:
    request_id = str(uuid4())
    token = signed(
        {
            "aud": "python-rag",
            "sub": request_id,
            "request_id": request_id,
            "token_type": "service",
            "tenant_id": tenant,
            "user_id": user,
            "kb_ids": kb_ids or [3],
            "department_ids": [8],
            "scope": [scope],
        }
        | claims
    )
    return {"Authorization": f"Bearer {token}", "X-Request-Id": request_id}


def document(
    content: bytes,
    *,
    tenant: int = 1,
    kb: int = 3,
    doc: int = 4,
    version: int = 1,
    task: int = 5,
    filename: str = "policy.txt",
    visibility: str = "TENANT",
    owner: int | None = None,
    department: int | None = None,
) -> dict:
    key = f"{tenant}/{kb}/{doc}/{version}"
    token = signed(
        {
            "aud": "object-storage",
            "sub": key,
            "token_type": "object_access",
            "tenant_id": tenant,
            "kb_id": kb,
            "doc_id": doc,
            "document_version": version,
            "object_key": key,
            "download_url": f"http://localhost:9000/documents/{key}?signed=yes",
            "content_sha256": hashlib.sha256(content).hexdigest(),
            "filename": filename,
            "visibility": visibility,
            "user_id": owner,
            "department_id": department,
        }
    )
    return {
        "task_id": task,
        "knowledge_base_id": kb,
        "document_id": doc,
        "document_version": version,
        "object_access_token": token,
    }


@pytest.fixture
def service():
    settings = Settings(
        app_env="test",
        llm_provider="mock",
        jwt_service_secret=SERVICE,
        jwt_callback_secret=CALLBACK,
    )
    state = State()
    engine = Engine(settings)
    contents: dict[str, bytes] = {}
    callbacks: list[dict] = []

    def download(request):
        return httpx.Response(200, content=contents[request.url.path])

    def callback(request):
        jwt.decode(
            request.headers["Authorization"][7:],
            CALLBACK,
            algorithms=["HS256"],
            audience="java-api",
            issuer="python-rag",
        )
        callbacks.append(__import__("json").loads(request.content))
        return httpx.Response(204)

    application = create_app(
        settings,
        state=state,
        engine=engine,
        objects=Objects(settings, httpx.Client(transport=httpx.MockTransport(download))),
        callback_client=httpx.Client(transport=httpx.MockTransport(callback)),
    )
    with TestClient(application) as client:
        yield client, application, contents, callbacks


def ingest(service, content: bytes, **options):
    client, application, contents, _ = service
    request = document(content, **options)
    tenant, kb, doc, version = (
        options.get("tenant", 1),
        options.get("kb", 3),
        options.get("doc", 4),
        options.get("version", 1),
    )
    contents[f"/documents/{tenant}/{kb}/{doc}/{version}"] = content
    response = client.post(
        "/rag/documents",
        json=request,
        headers=headers(tenant=tenant, kb_ids=[kb], scope="rag:documents")
        | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 202, response.text
    application.state.worker.tick()
    key = f"tenant:{tenant}:task:{request['task_id']}:execution"
    job = application.state.security_state.read_job(key)
    assert job["status"] == "SUCCESS", job
    return request
