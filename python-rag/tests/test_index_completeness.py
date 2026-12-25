"""Index availability and content-boundary regression cases for the Mock engine."""

import hashlib
import json
from uuid import uuid4

import pytest
from qdrant_client import models as qm

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant, ServiceContext
from app.security import BoundaryError


@pytest.fixture
def context():
    return ServiceContext(
        tenant_id=1,
        user_id=2,
        request_id="index-completeness-audit",
        kb_ids=[3],
        scope=["rag:documents", "rag:retrieve"],
    )


def grant(content: bytes, filename: str = "policy.txt") -> ObjectGrant:
    return ObjectGrant(
        tenant_id=1,
        kb_id=3,
        doc_id=4,
        document_version=1,
        object_key="1/3/4/1",
        download_url="http://localhost:9000/documents/1/3/4/1",
        content_sha256=hashlib.sha256(content).hexdigest(),
        filename=filename,
        visibility="TENANT",
    )


def test_interrupted_same_version_replay_preserves_published_evidence(context):
    engine = Engine(Settings())
    content = b"Travel reimbursement policy approval requires manager signature."
    object_grant = grant(content)
    try:
        engine.ingest(context, object_grant, content)
        assert engine.retrieve(context, "reimbursement policy", 3)
        checks = 0

        def lose_lease_after_upsert():
            nonlocal checks
            checks += 1
            if checks == 2:
                raise BoundaryError("STATE_CONFLICT", "execution lease lost", 409)

        # A fully published identical version may also be treated as a no-op.
        try:
            engine.ingest(context, object_grant, content, check_lease=lose_lease_after_upsert)
        except BoundaryError as exc:
            assert exc.code == "STATE_CONFLICT"
        assert engine.retrieve(context, "reimbursement policy", 3)
    finally:
        engine.client.close()


@pytest.mark.parametrize(
    "updates",
    [
        {"visibility": "USER", "user_id": 7},
        {"visibility": "DEPARTMENT", "department_id": 8},
        {"user_id": 7},
        {"department_id": 8},
        {"filename": "renamed-policy.txt"},
    ],
)
def test_published_version_rejects_changed_source_or_access_metadata(context, updates):
    engine = Engine(Settings())
    content = b"Travel reimbursement policy approval requires manager signature."
    object_grant = grant(content)
    try:
        engine.ingest(context, object_grant, content)
        with pytest.raises(BoundaryError) as rejected:
            engine.ingest(context, object_grant.model_copy(update=updates), content)
        assert rejected.value.code == "STATE_CONFLICT"
        assert engine.retrieve(context, "reimbursement policy", 3)
    finally:
        engine.client.close()


@pytest.mark.parametrize("corruption", ["point_id", "chunk_text"])
def test_published_replay_rejects_count_matching_but_corrupt_chunks(context, corruption):
    engine = Engine(Settings())
    content = b"Travel reimbursement policy approval requires manager signature."
    object_grant = grant(content)
    try:
        engine.ingest(context, object_grant, content)
        points, _ = engine.client.scroll(engine.settings.qdrant_collection, with_vectors=True)
        assert len(points) == 1
        point = points[0]
        replacement_id = point.id
        payload = dict(point.payload)
        if corruption == "point_id":
            replacement_id = str(uuid4())
            engine.client.delete(
                engine.settings.qdrant_collection,
                points_selector=qm.PointIdsList(points=[point.id]),
                wait=True,
            )
        else:
            node_content = json.loads(payload["_node_content"])
            node_content["text"] = "Corrupted unrelated evidence outside the signed document."
            payload["_node_content"] = json.dumps(node_content)
        engine.client.upsert(
            engine.settings.qdrant_collection,
            points=[qm.PointStruct(id=replacement_id, payload=payload, vector=point.vector)],
            wait=True,
        )
        # Preserve count, active flag, and document SHA metadata to exercise the
        # stronger invariant: the signed bytes must match every stored chunk.
        assert engine.client.count(engine.settings.qdrant_collection).count == 1
        with pytest.raises(BoundaryError) as rejected:
            engine.ingest(context, object_grant, content)
        assert rejected.value.code == "TASK_FAILED"
        assert rejected.value.status == 503
        remaining, _ = engine.client.scroll(engine.settings.qdrant_collection)
        assert len(remaining) == 1 and remaining[0].payload["active"] is True
    finally:
        engine.client.close()


def test_interrupted_version_switch_recovers_on_explicit_retry(context, monkeypatch):
    engine = Engine(Settings())
    old_content = b"Travel reimbursement policy old version."
    new_content = b"Travel reimbursement policy new version."
    old_grant = grant(old_content)
    new_grant = grant(new_content).model_copy(
        update={"document_version": 2, "object_key": "1/3/4/2"}
    )
    try:
        engine.ingest(context, old_grant, old_content)
        original_set_payload = engine.client.set_payload
        lease_valid = True

        def revoke_after_deactivation(*args, **kwargs):
            nonlocal lease_valid
            result = original_set_payload(*args, **kwargs)
            if args[1] == {"active": False}:
                lease_valid = False
            return result

        def check_lease():
            if not lease_valid:
                raise BoundaryError("STATE_CONFLICT", "execution lease lost", 409)

        monkeypatch.setattr(engine.client, "set_payload", revoke_after_deactivation)
        with pytest.raises(BoundaryError) as interrupted:
            engine.ingest(context, new_grant, new_content, check_lease=check_lease)
        assert interrupted.value.code == "STATE_CONFLICT"
        # ADR-0005 accepts this unavailable interval between two payload writes.
        assert engine.retrieve(context, "reimbursement policy", 3) == []
        monkeypatch.setattr(engine.client, "set_payload", original_set_payload)
        engine.ingest(context, new_grant, new_content)
        nodes = engine.retrieve(context, "reimbursement policy", 3)
        assert nodes and all(node.node.metadata["document_version"] == 2 for node in nodes)
    finally:
        engine.client.close()


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "An in-flight Qdrant activation outlives its Redis lease; cross-storage "
        "publication fencing or a Java current-version retrieval guard is required."
    ),
)
def test_stale_inflight_activation_cannot_republish_an_older_version(context, monkeypatch):
    engine = Engine(Settings())
    successor = Engine(Settings(), client=engine.client)
    old_content = b"Travel reimbursement policy old version."
    new_content = b"Travel reimbursement policy new version."
    old_grant = grant(old_content)
    new_grant = grant(new_content).model_copy(
        update={"document_version": 2, "object_key": "1/3/4/2"}
    )
    original_set_payload = engine.client.set_payload
    successor_published = False
    old_lease_valid = True

    def publish_successor_before_stale_write_completes(*args, **kwargs):
        nonlocal successor_published, old_lease_valid
        if not successor_published and args[1] == {"active": True}:
            # The old owner's last lease check has succeeded, but its activation
            # write has not reached Qdrant. A new owner completes version 2 first.
            successor_published = True
            old_lease_valid = False
            successor.ingest(context, new_grant, new_content)
        return original_set_payload(*args, **kwargs)

    def check_old_lease():
        if not old_lease_valid:
            raise BoundaryError("STATE_CONFLICT", "execution lease lost", 409)

    monkeypatch.setattr(
        engine.client, "set_payload", publish_successor_before_stale_write_completes
    )
    try:
        try:
            engine.ingest(context, old_grant, old_content, check_lease=check_old_lease)
        except BoundaryError as exc:
            assert exc.code == "STATE_CONFLICT"
        points, _ = engine.client.scroll(engine.settings.qdrant_collection)
        active_versions = {
            point.payload["document_version"] for point in points if point.payload["active"]
        }
        assert successor_published
        assert active_versions == {2}
    finally:
        engine.client.close()


def test_valid_long_filename_does_not_consume_the_chunk_budget(context):
    engine = Engine(Settings(chunk_size=64, chunk_overlap=8))
    content = b"Travel reimbursement policy approval requires manager signature."
    try:
        assert engine.ingest(context, grant(content, "a" * 100 + ".txt"), content) > 0
        assert engine.retrieve(context, "reimbursement policy", 3)
    finally:
        engine.client.close()


def test_source_filename_does_not_change_content_chunk_boundaries(context):
    content = (
        b"Travel reimbursement policy requires manager approval. "
        b"The finance team checks submitted receipts. " * 6
    )
    chunk_texts = []
    for filename in ["a.txt", "a" * 70 + ".txt"]:
        engine = Engine(Settings(chunk_size=128, chunk_overlap=8))
        try:
            engine.ingest(context, grant(content, filename), content)
            points, _ = engine.client.scroll(engine.settings.qdrant_collection, limit=100)
            nodes = engine.store.parse_to_query_result(points).nodes
            chunk_texts.append(sorted((node.node_id, node.get_content()) for node in nodes))
        finally:
            engine.client.close()
    assert chunk_texts[0] == chunk_texts[1]


def test_markdown_sections_do_not_claim_nonexistent_physical_pages(context):
    content = (
        b"# Travel policy\n\nTravel reimbursement requires receipts.\n\n"
        b"# Approval policy\n\nApproval requires manager signature.\n"
    )
    engine = Engine(Settings())
    try:
        assert engine.ingest(context, grant(content, "policy.md"), content) == 2
        nodes = engine.retrieve(context, "manager signature", 1)
        assert nodes
        assert engine.citation(nodes[0])["page"] == 1
    finally:
        engine.client.close()
