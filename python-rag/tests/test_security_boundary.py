from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

SECRET = "integration-test-secret-value-at-least-32-bytes"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app(Settings(jwt_secret=SECRET)))


def token(
    *,
    request_id: str,
    scopes: list[str] | None = None,
    tenant_id: int = 9001,
    user_id: int = 1001,
    kb_ids: list[int] | None = None,
    jti: str | None = None,
    issuer: str = "java-api",
    audience: str = "python-rag",
    kid: str = "java-api-v1",
    algorithm: str = "HS256",
) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": request_id,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=1),
        "jti": jti or str(uuid4()),
        "token_type": "service",
        "request_id": request_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "kb_ids": kb_ids or [2001],
        "department_ids": [10],
        "scope": scopes or ["rag:retrieve", "rag:chat", "rag:documents"],
    }
    return jwt.encode(claims, SECRET, algorithm=algorithm, headers={"kid": kid})


def headers(service_token: str, request_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {service_token}", "X-Request-Id": request_id}


def test_health_is_public(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "UP"}


def test_documents_require_authorized_knowledge_base_and_are_idempotent(client: TestClient) -> None:
    request_id = str(uuid4())
    service_token = token(request_id=request_id, jti=str(uuid4()))
    request = {
        "task_id": 7001,
        "knowledge_base_id": 2001,
        "document_id": 3001,
        "document_version": 1,
        "object_access_token": "java-issued-object-token",
    }
    request_headers = headers(service_token, request_id) | {"Idempotency-Key": "document-key-0001"}
    first = client.post("/rag/documents", json=request, headers=request_headers)
    assert first.status_code == 202
    assert first.json() == {
        "request_id": request_id,
        "task_id": 7001,
        "accepted": True,
    }

    replay = client.post("/rag/documents", json=request, headers=request_headers)
    assert replay.status_code == 401

    second_request_id = str(uuid4())
    idempotent = client.post(
        "/rag/documents",
        json=request,
        headers=headers(token(request_id=second_request_id, jti=str(uuid4())), second_request_id)
        | {"Idempotency-Key": "document-key-0001"},
    )
    assert idempotent.status_code == 202
    assert idempotent.json() == first.json()


def test_document_rejects_knowledge_base_outside_token_scope(client: TestClient) -> None:
    request_id = str(uuid4())
    service_token = token(request_id=request_id, jti=str(uuid4()), kb_ids=[2001])
    response = client.post(
        "/rag/documents",
        json={
            "task_id": 7001,
            "knowledge_base_id": 9999,
            "document_id": 3001,
            "document_version": 1,
            "object_access_token": "java-issued-object-token",
        },
        headers=headers(service_token, request_id) | {"Idempotency-Key": "document-key-0002"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_request_header_must_match_signed_request_id(client: TestClient) -> None:
    token_request_id = str(uuid4())
    service_token = token(request_id=token_request_id, jti=str(uuid4()))
    response = client.post(
        "/rag/retrieve",
        json={"question": "what is known?"},
        headers=headers(service_token, str(uuid4())),
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("claim_kwargs", "expected_status"),
    [
        ({"issuer": "untrusted-service"}, 401),
        ({"audience": "java-api"}, 401),
        ({"kid": "unknown-key"}, 401),
        ({"algorithm": "HS384"}, 401),
    ],
)
def test_service_identity_claims_are_bound(client: TestClient, claim_kwargs: dict[str, str], expected_status: int) -> None:
    request_id = str(uuid4())
    response = client.post(
        "/rag/retrieve",
        json={"question": "what is known?"},
        headers=headers(token(request_id=request_id, jti=str(uuid4()), **claim_kwargs), request_id),
    )
    assert response.status_code == expected_status


def test_scope_and_diagnostic_headers_cannot_expand_or_change_context(client: TestClient) -> None:
    request_id = str(uuid4())
    missing_scope = client.post(
        "/rag/retrieve",
        json={"question": "what is known?"},
        headers=headers(token(request_id=request_id, scopes=["rag:chat"], jti=str(uuid4())), request_id),
    )
    assert missing_scope.status_code == 403

    mismatched_request_id = str(uuid4())
    mismatched_header = client.post(
        "/rag/retrieve",
        json={"question": "what is known?"},
        headers=headers(token(request_id=mismatched_request_id, jti=str(uuid4())), mismatched_request_id)
        | {"X-Tenant-Id": "9999"},
    )
    assert mismatched_header.status_code == 401


def test_missing_claims_are_rejected(client: TestClient) -> None:
    request_id = str(uuid4())
    now = datetime.now(UTC)
    incomplete = jwt.encode(
        {
            "iss": "java-api",
            "aud": "python-rag",
            "sub": request_id,
            "iat": now,
            "nbf": now,
            "exp": now + timedelta(minutes=1),
            "jti": str(uuid4()),
            "token_type": "service",
            "request_id": request_id,
            "scope": ["rag:retrieve"],
        },
        SECRET,
        algorithm="HS256",
        headers={"kid": "java-api-v1"},
    )
    response = client.post(
        "/rag/retrieve",
        json={"question": "what is known?"},
        headers=headers(incomplete, request_id),
    )
    assert response.status_code == 401


def test_chat_explicitly_refuses_without_evidence(client: TestClient) -> None:
    request_id = str(uuid4())
    response = client.post(
        "/rag/chat",
        json={"question": "unsupported question"},
        headers=headers(token(request_id=request_id, jti=str(uuid4())), request_id),
    )
    assert response.status_code == 200
    assert response.json()["refusal_reason"] == "NO_RELIABLE_EVIDENCE"
