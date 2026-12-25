import json
from contextlib import contextmanager
from uuid import uuid4

import fakeredis
import httpx
from conftest import document, headers, ingest
from cryptography.fernet import Fernet

from app.state import State


@contextmanager
def held_lease(application, job):
    state = application.state.security_state
    key = f"tenant:{job['context']['tenant_id']}:kb:{job['payload']['knowledge_base_id']}:lease"
    owner = state.acquire(key)
    assert owner
    try:
        yield key, owner
    finally:
        state.release(key, owner)


def test_interrupted_indexing_resumes_with_explicit_retry_transition(service):
    client, application, contents, callbacks = service
    content = b"Interrupted policy indexing"
    contents["/documents/1/3/4/1"] = content
    assert (
        client.post(
            "/rag/documents",
            json=document(content),
            headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
        ).status_code
        == 202
    )
    worker = application.state.worker
    job = application.state.security_state.read_job("tenant:1:task:5:execution")
    with held_lease(application, job) as lease:
        worker.event(job, "PROCESSING", 10, lease)
        worker.event(job, "INDEXING", 50, lease)
    # The persisted state is all a newly started worker receives after interruption.
    worker.tick()
    assert [event["status"] for event in callbacks] == [
        "PROCESSING",
        "INDEXING",
        "RETRYING",
        "PROCESSING",
        "INDEXING",
        "SUCCESS",
    ]
    assert [event["sequence"] for event in callbacks] == list(range(1, 7))
    assert (
        application.state.engine.client.count(
            application.state.engine.settings.qdrant_collection
        ).count
        == 1
    )


def test_redis_atomic_inbox_survives_adapter_restart_and_encrypts_url():
    server = fakeredis.FakeServer()
    key = Fernet.generate_key().decode()
    a = State(encryption_key=key, client=fakeredis.FakeRedis(server=server, decode_responses=True))
    b = State(encryption_key=key, client=fakeredis.FakeRedis(server=server, decode_responses=True))
    context = {"tenant_id": 1, "user_id": 2, "request_id": str(uuid4())}
    payload = {"task_id": 3, "knowledge_base_id": 2}
    ack = a.submit(context, payload, {"download_url": "sensitive-signed-url"}, "stable", 86400)
    assert b.submit(context, payload, {}, "stable", 86400) == ack
    stored = a.get("tenant:1:task:3:execution")
    assert "sensitive-signed-url" not in stored
    assert (
        b.read_job("tenant:1:task:3:execution")["grant"]["download_url"] == "sensitive-signed-url"
    )
    lease = a.acquire("tenant:1:kb:2:lease")
    assert lease and b.acquire("tenant:1:kb:2:lease") is None
    b.release("tenant:1:kb:2:lease", "wrong-owner")
    assert b.acquire("tenant:1:kb:2:lease") is None
    a.release("tenant:1:kb:2:lease", lease)
    assert b.acquire("tenant:1:kb:2:lease")


def test_failed_callback_retries_same_event_without_reindexing(service):
    client, application, contents, callbacks = service
    delivered = []
    unavailable = True

    def callback(request):
        delivered.append(json.loads(request.content))
        return httpx.Response(503 if unavailable else 204)

    worker = application.state.worker
    worker.client = httpx.Client(transport=httpx.MockTransport(callback))
    ingest(service, "报销制度与审批说明".encode())
    count = application.state.engine.client.count(
        application.state.engine.settings.qdrant_collection
    ).count
    job_key = "tenant:1:task:5:execution"
    job = application.state.security_state.read_job(job_key)
    assert job["status"] == "SUCCESS" and job["sent"] == 0
    unavailable = False
    job["next_attempt"] = 0
    with held_lease(application, job) as lease:
        worker.save(job, lease)
    worker.tick()
    assert delivered[0] == delivered[1]
    assert application.state.security_state.read_job(job_key)["sent"] == 3
    assert (
        application.state.engine.client.count(
            application.state.engine.settings.qdrant_collection
        ).count
        == count
    )


def test_older_version_cannot_replace_newer(service):
    ingest(service, "报销制度新版本".encode(), version=2)
    client, application, contents, callbacks = service
    contents["/documents/1/3/4/1"] = "报销制度旧版本".encode()
    request = document(contents["/documents/1/3/4/1"], task=6)
    assert (
        client.post(
            "/rag/documents",
            json=request,
            headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
        ).status_code
        == 202
    )
    application.state.worker.tick()
    assert callbacks[-1]["status"] == "FAILED"
    assert callbacks[-1]["error_code"] == "STATE_CONFLICT"


def test_transient_storage_failure_retries_without_duplicate_points(service):
    client, application, contents, callbacks = service
    contents["/documents/1/3/4/1"] = b"Travel reimbursement policy"
    request = document(contents["/documents/1/3/4/1"])
    assert (
        client.post(
            "/rag/documents",
            json=request,
            headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
        ).status_code
        == 202
    )
    engine = application.state.engine
    original = engine.ingest
    failed = True

    def unavailable(*args, **kwargs):
        nonlocal failed
        if failed:
            failed = False
            raise RuntimeError("simulated transport error")
        return original(*args, **kwargs)

    engine.ingest = unavailable
    application.state.worker.tick()
    assert callbacks[-1]["status"] == "RETRYING"
    job = application.state.security_state.read_job("tenant:1:task:5:execution")
    job["next_attempt"] = 0
    with held_lease(application, job) as lease:
        application.state.worker.save(job, lease)
    application.state.worker.tick()
    assert callbacks[-1]["status"] == "SUCCESS"
    assert engine.client.count(engine.settings.qdrant_collection).count == 1
