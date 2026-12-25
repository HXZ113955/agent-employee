"""Verify immutable replay and nullable ACL identity using real Qdrant."""

import hashlib
import os
from uuid import uuid4

import pytest

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant, ServiceContext
from app.security import BoundaryError


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INFRA") != "1", reason="requires isolated test Compose stack"
)
def test_real_qdrant_published_replay_preserves_evidence_and_rejects_acl_change():
    settings = Settings(
        app_env="test",
        qdrant_url="http://127.0.0.1:16333",
        qdrant_collection=f"index_integrity_{uuid4().hex}",
    )
    engine = Engine(settings)
    content = b"Travel reimbursement requires manager approval."
    context = ServiceContext(
        tenant_id=1, user_id=2, request_id=str(uuid4()), kb_ids=[3], scope=["rag:documents"]
    )
    grant = ObjectGrant(
        tenant_id=1,
        kb_id=3,
        doc_id=4,
        document_version=1,
        object_key="1/3/4/1",
        download_url="http://localhost:9000/documents/1/3/4/1",
        content_sha256=hashlib.sha256(content).hexdigest(),
        filename="policy.txt",
        visibility="TENANT",
    )
    try:
        count = engine.ingest(context, grant, content)
        assert engine.ingest(context, grant, content) == count
        assert engine.client.count(settings.qdrant_collection).count == count
        assert engine.retrieve(context, "Travel reimbursement", 3)
        with pytest.raises(BoundaryError) as rejected:
            engine.ingest(
                context, grant.model_copy(update={"visibility": "USER", "user_id": 2}), content
            )
        assert rejected.value.code == "STATE_CONFLICT"
        assert engine.retrieve(context, "Travel reimbursement", 3)
    finally:
        engine.client.delete_collection(settings.qdrant_collection)
        engine.client.close()
