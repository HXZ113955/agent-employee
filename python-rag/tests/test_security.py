import hashlib
from time import time

import fakeredis
import jwt
import pytest
from conftest import SERVICE, USER, document, headers, signed

from app.config import Settings
from app.security import BoundaryError, Tokens
from app.state import State


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "worker"},
        {"aud": "java-api"},
        {"exp": 1},
        {"nbf": int(time()) + 600},
        {"tenant_id": True},
        {"user_id": 0},
        {"kb_ids": [0]},
        {"department_ids": [-1]},
        {"sub": "other"},
        {"token_type": "user"},
        {"jti": ""},
        {"iat": "wrong"},
    ],
)
def test_invalid_service_identity(service, claims):
    client, _, _, _ = service
    response = client.post("/rag/retrieve", json={"question": "test"}, headers=headers(**claims))
    assert response.status_code == 401


def test_replay_and_headers_and_scope(service):
    client, _, _, _ = service
    auth = headers()
    assert client.post("/rag/retrieve", json={"question": "test"}, headers=auth).status_code == 200
    assert client.post("/rag/retrieve", json={"question": "test"}, headers=auth).status_code == 401
    for forged in ({"X-Tenant-Id": "9"}, {"X-User-Id": "9"}):
        assert (
            client.post(
                "/rag/retrieve", json={"question": "test"}, headers=headers() | forged
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/rag/retrieve", json={"question": "test"}, headers=headers(scope="rag:chat")
        ).status_code
        == 403
    )


def test_body_cannot_inject_authority_or_echo_secrets(service):
    client, _, _, _ = service
    secret_text = "SECRET-DOCUMENT-CONTENT-DO-NOT-ECHO"
    response = client.post(
        "/rag/retrieve", json={"question": secret_text, "tenant_id": 9}, headers=headers()
    )
    assert response.status_code == 400
    assert secret_text not in response.text
    token = signed({"aud": "python-rag", "sub": "bad", "token_type": "user"}, USER, "user-v1")
    assert (
        client.post(
            "/rag/retrieve", json={"question": "test"}, headers={"Authorization": f"Bearer {token}"}
        ).status_code
        == 401
    )


def test_rotation_retirement_and_redis_multinstance_revocation():
    old = "old-j2p-test-key-01234567890123456789012345"
    config = Settings(
        jwt_service_secret=SERVICE,
        jwt_service_previous_secret=old,
        jwt_service_previous_key_id="j2p-v0",
    )
    server = fakeredis.FakeServer()
    state_a = State(client=fakeredis.FakeRedis(server=server, decode_responses=True))
    state_b = State(client=fakeredis.FakeRedis(server=server, decode_responses=True))
    auth = headers()
    claims = jwt.decode(
        auth["Authorization"][7:], SERVICE, algorithms=["HS256"], audience="python-rag"
    )
    rotated = signed(claims, old, "j2p-v0")
    Tokens(config, state_a).service(rotated, auth["X-Request-Id"], "rag:retrieve", {})
    with pytest.raises(BoundaryError):
        Tokens(config, state_b).service(rotated, auth["X-Request-Id"], "rag:retrieve", {})
    with pytest.raises(BoundaryError):
        Tokens(Settings(jwt_service_secret=SERVICE), State()).decode(
            rotated, "python-rag", "service", 60
        )
    digest = hashlib.sha256(b"revoked").hexdigest()
    state_a.put(f"security:revoked:{digest}", "1", 60)
    with pytest.raises(BoundaryError):
        state_b.consume("revoked", int(time()) + 60)


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://evil.example/documents/1/3/4/1",
        "http://localhost:9000@evil.example/x",
        "http://localhost:9000/documents/9/3/4/1",
        "file:///etc/passwd",
    ],
)
def test_object_ssrf_and_context(service, bad_url):
    client, _, _, _ = service
    request = document(b"hello")
    claims = jwt.decode(
        request["object_access_token"], SERVICE, algorithms=["HS256"], audience="object-storage"
    )
    request["object_access_token"] = signed(claims | {"download_url": bad_url})
    response = client.post(
        "/rag/documents",
        json=request,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": "safe-idempotency-key"},
    )
    assert response.status_code == 403
    assert bad_url not in response.text


def test_object_hash_mismatch_fails_without_publishing(service):
    client, application, contents, callbacks = service
    contents["/documents/1/3/4/1"] = b"tampered"
    response = client.post(
        "/rag/documents",
        json=document(b"expected"),
        headers=headers(scope="rag:documents") | {"Idempotency-Key": "safe-idempotency-key"},
    )
    assert response.status_code == 202
    application.state.worker.tick()
    assert callbacks[-1]["status"] == "FAILED"
    assert (
        application.state.engine.client.count(
            application.state.engine.settings.qdrant_collection
        ).count
        == 0
    )


def test_redis_failure_is_closed():
    server = fakeredis.FakeServer()
    client = fakeredis.FakeRedis(server=server, decode_responses=True)
    server.connected = False
    with pytest.raises(BoundaryError):
        State(client=client).consume("x", int(time()) + 60)
