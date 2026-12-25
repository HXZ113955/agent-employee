from uuid import uuid4

from conftest import document, headers


def test_delete_cancels_previously_queued_ingestion(service):
    client, application, contents, callbacks = service
    contents["/documents/1/3/4/1"] = b"Travel reimbursement policy"
    queued = document(contents["/documents/1/3/4/1"])
    assert (
        client.post(
            "/rag/documents",
            json=queued,
            headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
        ).status_code
        == 202
    )
    assert (
        client.post(
            "/rag/reindex",
            json={"task_id": 6, "knowledge_base_id": 3, "document_id": 4, "operation": "DELETE"},
            headers=headers(scope="rag:reindex") | {"Idempotency-Key": str(uuid4())},
        ).status_code
        == 202
    )
    state = application.state.security_state
    # Exercise a scheduler delivering delete before an earlier queued parser job.
    state.jobs = lambda: ["tenant:1:task:6:execution", "tenant:1:task:5:execution"]
    application.state.worker.tick()
    assert state.read_job("tenant:1:task:6:execution")["status"] == "SUCCESS"
    assert state.read_job("tenant:1:task:5:execution")["status"] == "FAILED"
    assert callbacks[-1]["error_code"] == "STATE_CONFLICT"
    assert (
        application.state.engine.client.count(
            application.state.engine.settings.qdrant_collection
        ).count
        == 0
    )
