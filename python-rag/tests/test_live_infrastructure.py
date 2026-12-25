import hashlib
import os
from datetime import timedelta
from io import BytesIO
from time import time
from uuid import uuid4

import httpx
import jwt
import pytest
from conftest import CALLBACK, SERVICE, headers, signed
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from minio import Minio

from app.config import Settings
from app.engine import Engine
from app.main import create_app
from app.state import State


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INFRA") != "1", reason="requires isolated test Compose stack"
)
def test_real_redis_qdrant_minio_roundtrip():
    tenant = int(time() * 1000000)
    collection = f"integration_{uuid4().hex}"
    bucket = f"integration-{uuid4().hex}"
    settings = Settings(
        app_env="test",
        jwt_service_secret=SERVICE,
        jwt_callback_secret=CALLBACK,
        redis_url="redis://127.0.0.1:16379/15",
        execution_encryption_key=Fernet.generate_key().decode(),
        qdrant_url="http://127.0.0.1:16333",
        qdrant_collection=collection,
        minio_bucket=bucket,
        minio_allowed_origins=["http://127.0.0.1:19000"],
    )
    minio = Minio(
        "127.0.0.1:19000",
        access_key="integration-only",
        secret_key="integration-only-disposable-password",
        secure=False,
    )
    content = "报销制度编号 LIVE-2026：出差费用需要经理审批。".encode()
    object_key = f"{tenant}/3/4/1"
    minio.make_bucket(bucket)
    minio.put_object(bucket, object_key, BytesIO(content), len(content))
    download_url = minio.presigned_get_object(bucket, object_key, expires=timedelta(minutes=5))
    grant = signed(
        {
            "aud": "object-storage",
            "sub": object_key,
            "token_type": "object_access",
            "tenant_id": tenant,
            "kb_id": 3,
            "doc_id": 4,
            "document_version": 1,
            "object_key": object_key,
            "download_url": download_url,
            "content_sha256": hashlib.sha256(content).hexdigest(),
            "filename": "policy.txt",
            "visibility": "TENANT",
        }
    )
    state = State(settings.redis_url, settings.execution_encryption_key)
    engine = Engine(settings)
    events = []

    def callback(request):
        claims = jwt.decode(
            request.headers["Authorization"][7:],
            CALLBACK,
            algorithms=["HS256"],
            audience="java-api",
            issuer="python-rag",
        )
        assert claims["tenant_id"] == tenant
        events.append(request.content)
        return httpx.Response(204)

    application = create_app(
        settings,
        state=state,
        engine=engine,
        callback_client=httpx.Client(transport=httpx.MockTransport(callback)),
    )
    try:
        with TestClient(application) as client:
            req = {
                "task_id": 5,
                "knowledge_base_id": 3,
                "document_id": 4,
                "document_version": 1,
                "object_access_token": grant,
            }
            auth = headers(tenant=tenant, scope="rag:documents") | {"Idempotency-Key": str(uuid4())}
            assert client.post("/rag/documents", json=req, headers=auth).status_code == 202
            assert client.post("/rag/documents", json=req, headers=auth).status_code == 401
            application.state.worker.tick()
            assert state.read_job(f"tenant:{tenant}:task:5:execution")["status"] == "SUCCESS"
            assert len(events) == 3
            result = client.post(
                "/rag/retrieve",
                json={"question": "LIVE-2026 报销制度"},
                headers=headers(tenant=tenant),
            )
            assert result.status_code == 200 and result.json()["candidates"]
            other = client.post(
                "/rag/retrieve",
                json={"question": "LIVE-2026 报销制度"},
                headers=headers(tenant=tenant + 1),
            )
            assert other.json()["candidates"] == []
            delete = {"task_id": 6, "knowledge_base_id": 3, "document_id": 4, "operation": "DELETE"}
            assert (
                client.post(
                    "/rag/reindex",
                    json=delete,
                    headers=headers(tenant=tenant, scope="rag:reindex")
                    | {"Idempotency-Key": str(uuid4())},
                ).status_code
                == 202
            )
            application.state.worker.tick()
            assert engine.client.count(collection).count == 0
            engine.client.delete_collection(collection)
    finally:
        # Only this test's own objects/tenant keys are removed, never flush a shared Redis DB.
        minio.remove_object(bucket, object_key)
        minio.remove_bucket(bucket)
        for key in state.redis.scan_iter(f"tenant:{tenant}:*"):
            state.redis.delete(key)
