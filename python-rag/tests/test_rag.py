from io import BytesIO
from uuid import uuid4

from conftest import document, headers, ingest
from docx import Document
from reportlab.pdfgen.canvas import Canvas


def retrieve(client, text="报销制度", **context):
    response = client.post("/rag/retrieve", json={"question": text}, headers=headers(**context))
    assert response.status_code == 200, response.text
    return response.json()["candidates"]


def test_ingestion_hybrid_citations_and_cross_tenant(service):
    ingest(service, "租户A报销制度编号 RULE-A-2026：审批需要经理签字。".encode())
    ingest(service, "租户B报销制度编号 RULE-B-2026：审批需要财务签字。".encode(), tenant=9, task=6)
    client, _, _, callbacks = service
    candidates = retrieve(client, "RULE-A-2026 报销制度")
    assert candidates and all(c["tenant_id"] == 1 for c in candidates)
    assert all(c["document_id"] == 4 and c["page"] == 1 and c["chunk_id"] for c in candidates)
    assert retrieve(client, kb_ids=[999]) == []
    assert all(c["tenant_id"] == 9 for c in retrieve(client, tenant=9))
    assert [event["status"] for event in callbacks[:3]] == ["PROCESSING", "INDEXING", "SUCCESS"]
    assert [event["sequence"] for event in callbacks[:3]] == [1, 2, 3]


def test_visibility_user_department(service):
    ingest(service, "个人报销审批说明".encode(), visibility="USER", owner=7)
    client, _, _, _ = service
    assert retrieve(client) == []
    assert retrieve(client, user=7)
    ingest(
        service, "部门报销审批说明".encode(), visibility="DEPARTMENT", department=8, doc=6, task=8
    )
    assert retrieve(client)
    assert retrieve(client, department_ids=[99]) == []


def test_idempotent_upsert_version_switch_and_deletion(service):
    content = "报销制度旧版本".encode()
    ingest(service, content)
    ingest(service, content, task=6)
    client, application, _, _ = service
    engine = application.state.engine
    assert engine.client.count(engine.settings.qdrant_collection).count == 1
    ingest(service, "报销制度新版本".encode(), version=2, task=7)
    assert all(c["document_version"] == 2 for c in retrieve(client))
    for task in [8, 9]:
        response = client.post(
            "/rag/reindex",
            json={"task_id": task, "knowledge_base_id": 3, "document_id": 4, "operation": "DELETE"},
            headers=headers(scope="rag:reindex") | {"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 202
        application.state.worker.tick()
    assert retrieve(client) == []
    assert engine.client.count(engine.settings.qdrant_collection).count == 0


def test_chat_refusal_and_sse(service):
    client, _, _, _ = service
    response = client.post(
        "/rag/chat", json={"question": "没有证据的问题"}, headers=headers(scope="rag:chat")
    )
    assert response.json()["refusal_reason"] == "NO_RELIABLE_EVIDENCE"
    ingest(service, "报销制度审批需要经理签字。".encode())
    response = client.post(
        "/rag/chat",
        json={"question": "报销制度", "stream": True},
        headers=headers(scope="rag:chat"),
    )
    assert "text/event-stream" in response.headers["content-type"]
    assert "event: answer" in response.text and "event: done" in response.text
    assert '"citations":' in response.text and '"provider": "mock"' in response.text


def test_all_document_formats_use_upstream_readers(service):
    pdf = BytesIO()
    canvas = Canvas(pdf)
    canvas.drawString(40, 700, "Company travel reimbursement policy.")
    canvas.showPage()
    canvas.save()
    docx = BytesIO()
    word = Document()
    word.add_paragraph("Company travel reimbursement policy.")
    word.save(docx)
    fixtures = [
        ("policy.pdf", pdf.getvalue()),
        ("policy.docx", docx.getvalue()),
        ("policy.md", b"# Reimbursement\n\nCompany travel policy."),
        ("policy.txt", b"Company travel reimbursement policy."),
    ]
    for number, (name, content) in enumerate(fixtures, 10):
        ingest(service, content, filename=name, doc=number, task=number)
    client, _, _, _ = service
    assert retrieve(client, "Company travel reimbursement policy")


def test_idempotency_conflicts_are_detected_and_tenant_scoped(service):
    client, _, _, _ = service
    key = "stable-idempotency-key"
    req = document(b"same payload")
    first = client.post(
        "/rag/documents",
        json=req,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": key},
    )
    second = client.post(
        "/rag/documents",
        json=req,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": key},
    )
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    req["task_id"] = 99
    conflict = client.post(
        "/rag/documents",
        json=req,
        headers=headers(scope="rag:documents") | {"Idempotency-Key": key},
    )
    assert conflict.status_code == 409
    other = client.post(
        "/rag/documents",
        json=document(b"other", tenant=9),
        headers=headers(tenant=9, scope="rag:documents") | {"Idempotency-Key": key},
    )
    assert other.status_code == 202
