"""Regressions for workers that resume after their KB lease has changed owner."""

from contextlib import suppress
from time import time
from types import SimpleNamespace
from uuid import uuid4

import fakeredis
import httpx
import pytest

from app.config import Settings
from app.models import ServiceContext
from app.security import BoundaryError, Tokens
from app.state import State
from app.worker import Worker


@pytest.mark.parametrize("use_redis", [False, True])
def test_lost_lease_cannot_replace_successor_events_or_terminal_state(use_redis):
    settings = Settings(jwt_callback_secret="p2j-test-key-0123456789012345678901234567890")
    state = State(client=fakeredis.FakeRedis(decode_responses=True)) if use_redis else State()
    context = ServiceContext(
        tenant_id=1,
        user_id=2,
        request_id=str(uuid4()),
        kb_ids=[3],
        scope=["rag:reindex"],
    )
    payload = {
        "task_id": 5,
        "knowledge_base_id": 3,
        "document_id": 4,
        "operation": "DELETE",
    }
    state.submit(context.model_dump(), payload, None, str(uuid4()), 86400)
    job_key = "tenant:1:task:5:execution"
    lease_key = "tenant:1:kb:3:lease"
    successor_snapshot = {}
    entered = False

    def delete(*args, check_lease, **kwargs):
        nonlocal entered
        if entered:
            check_lease()
            return
        entered = True
        # Model a stalled owner whose lease expired before it resumed. The
        # successor recovered the persisted INDEXING attempt and completed it.
        old_owner = state.get(lease_key)
        state.release(lease_key, old_owner)
        assert state.get(lease_key) is None
        successor.tick()
        successor_snapshot.update(state.read_job(job_key))
        check_lease()

    engine = SimpleNamespace(
        provider=SimpleNamespace(model_name="mock-char-hash-v1"), delete=delete
    )
    old = Worker(
        settings,
        state,
        engine,
        SimpleNamespace(),
        Tokens(settings, state),
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(204))),
    )
    successor = Worker(
        settings,
        state,
        engine,
        SimpleNamespace(),
        Tokens(settings, state),
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(204))),
    )
    try:
        # A lost lease may abort this tick; it must never persist a new FAILED
        # event from the stale copy or discard events committed by the successor.
        with suppress(BoundaryError):
            old.tick()
        assert successor_snapshot["status"] == "SUCCESS"
        stored = state.read_job(job_key)
        assert stored["status"] == "SUCCESS"
        assert stored["events"] == successor_snapshot["events"]
        assert [event["sequence"] for event in stored["events"]] == list(range(1, 7))
    finally:
        old.close()
        successor.close()


@pytest.mark.parametrize("use_redis", [False, True])
def test_callback_ack_after_lease_loss_cannot_regress_successor_delivery(use_redis):
    settings = Settings(jwt_callback_secret="p2j-test-key-0123456789012345678901234567890")
    state = State(client=fakeredis.FakeRedis(decode_responses=True)) if use_redis else State()
    context = ServiceContext(
        tenant_id=1,
        user_id=2,
        request_id=str(uuid4()),
        kb_ids=[3],
        scope=["rag:reindex"],
    )
    state.submit(
        context.model_dump(),
        {"task_id": 5, "knowledge_base_id": 3, "operation": "DELETE"},
        None,
        str(uuid4()),
        86400,
    )
    job_key = "tenant:1:task:5:execution"
    lease_key = "tenant:1:kb:3:lease"
    completed = state.read_job(job_key)
    completed["events"] = [
        {
            "event_id": str(uuid4()),
            "sequence": sequence,
            "task_id": 5,
            "status": status,
            "progress": progress,
            "request_id": context.request_id,
            "index_version": "mock-char-hash-v1",
        }
        for sequence, status, progress in (
            (1, "PROCESSING", 10),
            (2, "INDEXING", 70),
            (3, "SUCCESS", 100),
        )
    ]
    completed["status"] = "SUCCESS"
    state.put(job_key, state.seal(completed), 86400)
    successor_snapshot = {}
    posts = 0

    def stale_callback(request):
        nonlocal posts
        posts += 1
        if posts == 1:
            # The HTTP acknowledgement arrives after a successor already sent
            # the complete outbox. Its delivery offset must never move backward.
            state.release(lease_key, state.get(lease_key))
            successor.tick()
            successor_snapshot.update(state.read_job(job_key))
            return httpx.Response(204)
        return httpx.Response(503)

    engine = SimpleNamespace(provider=SimpleNamespace(model_name="mock-char-hash-v1"))
    old = Worker(
        settings,
        state,
        engine,
        SimpleNamespace(),
        Tokens(settings, state),
        httpx.Client(transport=httpx.MockTransport(stale_callback)),
    )
    successor = Worker(
        settings,
        state,
        engine,
        SimpleNamespace(),
        Tokens(settings, state),
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(204))),
    )
    try:
        with suppress(BoundaryError):
            old.tick()
        assert successor_snapshot["sent"] == 3
        stored = state.read_job(job_key)
        assert stored["sent"] == 3
        assert stored["events"] == successor_snapshot["events"]
    finally:
        old.close()
        successor.close()


@pytest.mark.parametrize("use_redis", [False, True])
@pytest.mark.parametrize(
    "stale_reason", ["snapshot", "expired_lease", "new_owner", "expired_inbox"]
)
def test_execution_snapshot_cannot_overwrite_or_revive_stale_job(
    use_redis, stale_reason, monkeypatch
):
    state = State(client=fakeredis.FakeRedis(decode_responses=True)) if use_redis else State()
    context = {"tenant_id": 1, "user_id": 2, "request_id": str(uuid4())}
    state.submit(
        context,
        {"task_id": 5, "knowledge_base_id": 3, "operation": "DELETE"},
        None,
        str(uuid4()),
        600,
    )
    job_key = "tenant:1:task:5:execution"
    lease_key = "tenant:1:kb:3:lease"
    owner = state.acquire(lease_key, ttl=1200 if stale_reason == "expired_inbox" else 300)
    stale = state.read_job(job_key)
    if stale_reason in {"snapshot", "new_owner"}:
        if stale_reason == "new_owner":
            state.release(lease_key, owner)
            current_owner = state.acquire(lease_key, ttl=300)
            assert current_owner and current_owner != owner
        else:
            current_owner = owner
        latest = state.read_job(job_key)
        latest["status"] = "SUCCESS"
        latest["events"] = [{"event_id": str(uuid4()), "sequence": 1, "status": "SUCCESS"}]
        state.save_job(latest, 600, (lease_key, current_owner))
    else:
        expired_key = job_key if stale_reason == "expired_inbox" else lease_key
        if use_redis:
            # EXPIREAT models a TTL that elapsed while the worker was stalled.
            state.redis.expireat(expired_key, 1)
        else:
            now = time()
            elapsed = 601 if stale_reason == "expired_inbox" else 301
            monkeypatch.setattr("app.state.time", lambda: now + elapsed)
        if stale_reason == "expired_inbox":
            assert state.get(lease_key) == owner
            assert state.read_job(job_key) is None
        else:
            assert state.get(lease_key) is None
            assert state.read_job(job_key)["status"] == "PENDING"
    expected = state.get(job_key)
    stale["status"] = "FAILED"
    stale["events"] = [{"event_id": str(uuid4()), "sequence": 1, "status": "FAILED"}]
    with pytest.raises(BoundaryError) as rejected:
        state.save_job(stale, 600, (lease_key, owner))
    assert rejected.value.code == "STATE_CONFLICT"
    assert rejected.value.status == 409
    assert state.get(job_key) == expected
