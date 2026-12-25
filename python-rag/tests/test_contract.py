"""Verify generated request constraints and actual response/stream contracts."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

import jwt
import pytest
import yaml
from conftest import SERVICE, document, headers, ingest
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate
from openapi_spec_validator.readers import read_from_filename

from app.models import ChatRequest, DocumentRequest, ReindexRequest, RetrieveRequest

ROOT = Path(__file__).resolve().parents[2]
REQUEST_ID = "39fe3aa0-4515-47b4-8c23-a22dd9b9cdaf"


@pytest.fixture(scope="module")
def specification():
    spec, _ = read_from_filename(str(ROOT / "contracts/openapi/python-rag.yaml"))
    validate(spec)
    java, _ = read_from_filename(str(ROOT / "contracts/openapi/java-api.yaml"))
    validate(java)
    return spec


def _validator(spec: dict, name: str):
    return Draft202012Validator(
        {"$ref": f"#/components/schemas/{name}", "components": spec["components"]},
        format_checker=FormatChecker(),
    )


def _normalize(schema, *, omit_null_defaults=False):
    if isinstance(schema, dict):
        return {
            key: _normalize(value, omit_null_defaults=omit_null_defaults)
            for key, value in schema.items()
            if key not in {"title", "description"}
            and not (
                omit_null_defaults
                and key == "default"
                and value is None
                and any(choice.get("type") == "null" for choice in schema.get("anyOf", []))
            )
        }
    if isinstance(schema, list):
        return [_normalize(value, omit_null_defaults=omit_null_defaults) for value in schema]
    return schema


def _citation():
    return {
        "tenant_id": 1,
        "knowledge_base_id": 3,
        "document_id": 4,
        "document_version": 1,
        "chunk_id": "7a94ec24-b390-5290-9fe7-1cc7ebdbcfd6",
        "page": 1,
        "source": "synthetic-policy.txt",
        "score": 0.8,
        "embedding_model_version": "mock-char-hash-v1",
    }


def _metadata():
    return {
        "llm_model": "deepseek-flash",
        "prompt_version": "deepseek-grounded-v1",
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        "generation_elapsed_ms": 12.0,
    }


def _mock_chat():
    return {
        "request_id": REQUEST_ID,
        "answer": "Mock 模式：仅展示检索证据，不生成事实回答。",
        "citations": [_citation()],
        "provider": "mock",
        "retrieval_provider": "mock",
    }


def _refusal():
    return {
        "request_id": REQUEST_ID,
        "answer": "无法从知识库确认",
        "citations": [],
        "provider": "deepseek",
        "retrieval_provider": "mock",
        "refusal_reason": "NO_RELIABLE_EVIDENCE",
    }


def _deepseek_chat():
    return _mock_chat() | {
        "provider": "deepseek",
        "answer": "报销需要经理审批。",
        "citations": [_citation() | {"quote": "报销需要经理审批。"}],
        **_metadata(),
    }


def _sample(name: str):
    return {
        "AckResponse": {"request_id": REQUEST_ID, "task_id": 5, "accepted": True},
        "RetrieveResponse": {
            "request_id": REQUEST_ID,
            "candidates": [_citation()],
            "elapsed_ms": 1.0,
            "provider": "mock",
        },
        "ChatResponse": _mock_chat(),
        "Citation": _citation(),
        "HealthResponse": {
            "status": "UP",
            "provider": "mock",
            "retrieval_provider": "mock",
            "llm_provider": "mock",
        },
        "ErrorResponse": {
            "request_id": "unknown",
            "code": "AUTHENTICATION_FAILED",
            "message": "service Bearer token required",
            "data": None,
        },
        "ChatAnswerEvent": {"event": "answer", "data": _mock_chat()},
        "ChatDoneEvent": {"event": "done", "data": {"complete": True}},
    }[name]


def test_full_request_schemas_match_runtime_and_models(service, specification):
    _, application, _, _ = service
    runtime = application.openapi()
    assert application.version == specification["info"]["version"] == "1.2.1"
    for path in ("/rag/documents", "/rag/reindex", "/rag/retrieve", "/rag/chat"):
        assert (
            runtime["paths"][path]["post"]["operationId"]
            == specification["paths"][path]["post"]["operationId"]
        )
    for model in (DocumentRequest, ReindexRequest, RetrieveRequest, ChatRequest):
        contract = deepcopy(specification["components"]["schemas"][model.__name__])
        contract.pop("allOf", None)  # Conditional validators are represented separately below.
        # FastAPI omits default:null; all explicit defaults remain checked against the model.
        assert _normalize(
            runtime["components"]["schemas"][model.__name__], omit_null_defaults=True
        ) == _normalize(contract, omit_null_defaults=True)
        assert _normalize(model.model_json_schema()) == _normalize(contract)


@pytest.mark.parametrize("operation", ["UPSERT", "REINDEX"])
@pytest.mark.parametrize("field", ["document_id", "document_version", "object_access_token"])
def test_reindex_conditional_schema_rejects_null_required_context(specification, operation, field):
    payload = document(b"synthetic boundary") | {"operation": operation}
    validator = _validator(specification, "ReindexRequest")
    validator.validate(payload)
    payload[field] = None
    assert not validator.is_valid(payload)


@pytest.mark.parametrize(
    ("visibility", "owner"), [("USER", "user_id"), ("DEPARTMENT", "department_id")]
)
def test_object_claim_schema_requires_owner_without_caller_binding(
    specification, visibility, owner
):
    payload = document(b"synthetic boundary", visibility=visibility, owner=7, department=9)
    claims = jwt.decode(
        payload["object_access_token"], SERVICE, algorithms=["HS256"], audience="object-storage"
    )
    validator = _validator(specification, "ObjectAccessClaims")
    validator.validate(claims)
    claims[owner] = None
    assert not validator.is_valid(claims)


def test_actual_ack_nonempty_retrieval_and_mock_chat_match_contract(service, specification):
    client, application, contents, _ = service
    text = "合成报销制度规定，费用需要经理审批。".encode()
    contents["/documents/1/3/4/1"] = text
    ack = client.post(
        "/rag/documents",
        json=document(text),
        headers=headers(scope="rag:documents") | {"Idempotency-Key": str(uuid4())},
    )
    assert ack.status_code == 202
    _validator(specification, "AckResponse").validate(ack.json())
    application.state.worker.tick()
    retrieval = client.post(
        "/rag/retrieve", json={"question": "报销费用经理审批"}, headers=headers()
    )
    assert retrieval.status_code == 200 and retrieval.json()["candidates"]
    _validator(specification, "RetrieveResponse").validate(retrieval.json())
    chat = client.post(
        "/rag/chat",
        json={"question": "报销费用经理审批"},
        headers=headers(scope="rag:chat"),
    )
    assert chat.status_code == 200 and chat.json()["citations"]
    _validator(specification, "ChatResponse").validate(chat.json())
    for response in (ack, retrieval, chat):
        UUID(response.headers["X-Request-Id"])


def test_actual_mock_refusal_and_invalid_identity_match_contract(service, specification):
    client, _, _, _ = service
    refusal = client.post(
        "/rag/chat", json={"question": "无证据合成问题"}, headers=headers(scope="rag:chat")
    )
    assert refusal.status_code == 200
    _validator(specification, "ChatResponse").validate(refusal.json())
    assert refusal.json()["refusal_reason"] == "NO_RELIABLE_EVIDENCE"
    invalid = client.post("/rag/retrieve", json={"question": "synthetic"})
    assert invalid.status_code == 401
    _validator(specification, "ErrorResponse").validate(invalid.json())
    UUID(invalid.headers["X-Request-Id"])


def test_actual_health_and_metrics_identity_match_contract(service, specification):
    client, _, _, _ = service
    health = client.get("/health")
    assert health.status_code == 200
    _validator(specification, "HealthResponse").validate(health.json())
    UUID(health.headers["X-Request-Id"])
    for auth, status in (({}, 401), (headers(), 403)):
        denied = client.get("/metrics", headers=auth)
        assert denied.status_code == status
        _validator(specification, "ErrorResponse").validate(denied.json())
    metrics = client.get("/metrics", headers=headers(scope="rag:metrics"))
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain")
    assert "rag_requests_total" in metrics.text
    metrics_schema = specification["paths"]["/metrics"]["get"]["responses"]["200"]["content"][
        "text/plain"
    ]["schema"]
    Draft202012Validator(metrics_schema).validate(metrics.text)
    UUID(metrics.headers["X-Request-Id"])


def test_actual_sse_events_follow_named_schemas_and_order(service, specification):
    client, _, _, _ = service
    ingest(service, "合成报销费用需要经理审批。".encode())
    response = client.post(
        "/rag/chat",
        json={"question": "报销费用经理审批", "stream": True},
        headers=headers(scope="rag:chat"),
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    operation = specification["paths"]["/rag/chat"]["post"]
    parsed = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.splitlines()
        event = {
            "event": name.removeprefix("event: "),
            "data": json.loads(data.removeprefix("data: ")),
        }
        ref = operation["x-sse-events"][event["event"]]["$ref"]
        _validator(specification, ref.rsplit("/", 1)[1]).validate(event)
        parsed.append(event["event"])
    assert parsed == operation["x-sse-order"] == ["answer", "done"]
    assert operation["x-sse-replay"] is False


STABLE_FIELDS = {
    "AckResponse": ["request_id", "task_id", "accepted"],
    "RetrieveResponse": ["request_id", "candidates", "elapsed_ms", "provider"],
    "ChatResponse": ["request_id", "answer", "citations", "provider", "retrieval_provider"],
    "Citation": [
        "tenant_id",
        "knowledge_base_id",
        "document_id",
        "document_version",
        "chunk_id",
        "page",
        "source",
        "score",
        "embedding_model_version",
    ],
    "HealthResponse": ["status", "provider", "retrieval_provider", "llm_provider"],
    "ErrorResponse": ["request_id", "code", "message", "data"],
    "ChatAnswerEvent": ["event", "data"],
    "ChatDoneEvent": ["event", "data"],
}


@pytest.mark.parametrize(
    ("name", "field"), [(name, field) for name, fields in STABLE_FIELDS.items() for field in fields]
)
def test_response_schema_rejects_missing_stable_fields(specification, name, field):
    payload = _sample(name)
    validator = _validator(specification, name)
    validator.validate(payload)
    payload.pop(field)
    assert not validator.is_valid(payload)


@pytest.mark.parametrize("field", ["llm_model", "prompt_version", "usage", "generation_elapsed_ms"])
def test_chat_rejects_incomplete_model_metadata_bundle(specification, field):
    validator = _validator(specification, "ChatResponse")
    complete = _deepseek_chat()
    validator.validate(complete)
    complete.pop(field)
    assert not validator.is_valid(complete)
    no_candidates = _refusal() | {field: _metadata()[field]}
    assert not validator.is_valid(no_candidates)


def test_deepseek_refusal_accepts_absent_or_complete_call_metadata(specification):
    validator = _validator(specification, "ChatResponse")
    validator.validate(_refusal())  # No candidates: the generator was not called.
    validator.validate(_refusal() | _metadata())  # Model judged retrieved evidence insufficient.
    invalid = _refusal() | {"citations": [_citation() | {"quote": "synthetic"}]}
    assert not validator.is_valid(invalid)


def test_deepseek_quote_answer_and_selected_limits_are_enforced(specification):
    validator = _validator(specification, "ChatResponse")
    payload = _deepseek_chat()
    payload["citations"][0]["quote"] = "界" * 4096
    payload["answer"] = "界" * 8192
    validator.validate(payload)
    payload["citations"][0]["quote"] += "界"
    assert not validator.is_valid(payload)
    payload = _deepseek_chat()
    payload["answer"] = "界" * 8193
    assert not validator.is_valid(payload)
    payload = _deepseek_chat()
    payload["citations"][0].pop("quote")
    assert not validator.is_valid(payload)
    payload = _deepseek_chat()
    payload["citations"] = [
        payload["citations"][0] | {"chunk_id": f"synthetic-{index}"} for index in range(20)
    ]
    validator.validate(payload)
    payload["citations"].append(payload["citations"][0])
    assert not validator.is_valid(payload)


def test_sync_import_does_not_write_any_contract():
    source = """from pathlib import Path
def forbidden_write(*args, **kwargs):
    raise AssertionError('contract write during import')
Path.write_text = forbidden_write
Path.write_bytes = forbidden_write
import scripts.sync_contract
"""
    result = subprocess.run(
        [sys.executable, "-c", source],
        cwd=ROOT / "python-rag",
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_synchronize_is_pure_and_render_is_idempotent(specification):
    from scripts.sync_contract import render, synchronize

    source = deepcopy(specification)
    before = deepcopy(source)
    result = synchronize(source)
    assert source == before
    assert render(synchronize(result)) == render(result)
    drift = deepcopy(specification)
    drift["security"] = []
    drift["paths"]["/rag/retrieve"]["post"]["security"] = []
    drift["components"]["parameters"]["RequestId"]["required"] = False
    fixed = synchronize(drift)
    assert fixed["security"] == [{"serviceJwt": []}]
    assert fixed["paths"]["/rag/retrieve"]["post"]["security"] == [{"serviceJwt": []}]
    assert fixed["components"]["parameters"]["RequestId"]["required"] is True


def test_check_mode_detects_drift_without_writing_and_update_is_deterministic(
    tmp_path, specification
):
    from scripts.sync_contract import render

    drift = deepcopy(specification)
    drift["components"]["schemas"]["RetrieveRequest"]["properties"]["top_k"]["maximum"] = 49
    path = tmp_path / "synthetic-contract.yaml"
    path.write_text(render(drift), encoding="utf-8", newline="\n")
    original = path.read_bytes()
    modified = path.stat().st_mtime_ns
    command = [sys.executable, "-m", "scripts.sync_contract", "--path", str(path)]
    check = subprocess.run(
        command + ["--check"], cwd=ROOT / "python-rag", capture_output=True, text=True, check=False
    )
    assert check.returncode == 1
    assert "drift" in check.stdout
    assert path.read_bytes() == original and path.stat().st_mtime_ns == modified
    update = subprocess.run(
        command, cwd=ROOT / "python-rag", capture_output=True, text=True, check=False
    )
    assert update.returncode == 0, update.stderr
    generated = path.read_bytes()
    assert (
        yaml.safe_load(generated)["components"]["schemas"]["RetrieveRequest"]["properties"][
            "top_k"
        ]["maximum"]
        == 50
    )
    check = subprocess.run(
        command + ["--check"], cwd=ROOT / "python-rag", capture_output=True, text=True, check=False
    )
    assert check.returncode == 0, check.stderr
    assert path.read_bytes() == generated
    update = subprocess.run(
        command, cwd=ROOT / "python-rag", capture_output=True, text=True, check=False
    )
    assert update.returncode == 0
    assert path.read_bytes() == generated


def test_security_parameters_and_response_headers_are_declared(specification):
    for route, item in specification["paths"].items():
        operation = item["get" if route in {"/health", "/metrics"} else "post"]
        for response in operation["responses"].values():
            assert response["headers"]["X-Request-Id"] == {"$ref": "#/components/headers/RequestId"}
        if route != "/health":
            assert operation["security"] == [{"serviceJwt": []}]
            references = {parameter["$ref"] for parameter in operation["parameters"]}
            assert "#/components/parameters/RequestId" in references
            assert "#/components/parameters/DiagnosticTenantId" in references
            assert "#/components/parameters/DiagnosticUserId" in references
    assert specification["paths"]["/health"]["get"]["security"] == []


def test_only_authorized_adapter_calls_qdrant_query():
    for source in (ROOT / "python-rag/app").glob("*.py"):
        if source.name != "engine.py":
            assert "query_points(" not in source.read_text(encoding="utf-8")
            assert "query_batch_points(" not in source.read_text(encoding="utf-8")
