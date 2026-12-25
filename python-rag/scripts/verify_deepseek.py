"""Bounded real DeepSeek acceptance over synthetic corpus and authenticated RAG HTTP routes."""

import argparse
import hashlib
import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter, time
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from openapi_spec_validator.readers import read_from_filename

from app.config import Settings
from app.engine import Engine
from app.main import create_app
from app.models import ObjectGrant, ServiceContext

ROOT = Path(__file__).resolve().parents[1]
TENANT = 90000001
SYNTHETIC_TENANTS = [TENANT, TENANT + 6, TENANT + 9]
CASES = {
    "gate-01": [r"直属经理", r"1[,，]?800"],
    "gate-02": [r"15"],
    "gate-03": [r"18"],
    "gate-18": [],
    "gate-20": [],
    "gate-22": [],
    "gate-25": [],
    "gate-31": [],
    "gate-33": [],
    "gate-35": [r"90"],
    "probe-02": [r"12"],
}


def remap(tenant: int) -> int:
    return TENANT if tenant == 1 else TENANT + tenant


def auth(settings: Settings, case: dict, scope: str) -> dict:
    rid, now = str(uuid4()), int(time())
    claims = {
        "iss": "java-api",
        "aud": "python-rag",
        "sub": rid,
        "request_id": rid,
        "token_type": "service",
        "iat": now,
        "nbf": now,
        "exp": now + 60,
        "jti": str(uuid4()),
        "tenant_id": remap(case["tenant_id"]),
        "user_id": case["user_id"],
        "kb_ids": case["kb_ids"],
        "department_ids": case["department_ids"],
        "scope": [scope],
    }
    token = jwt.encode(
        claims,
        settings.jwt_service_secret,
        algorithm="HS256",
        headers={"kid": settings.jwt_service_key_id},
    )
    return {"Authorization": f"Bearer {token}", "X-Request-Id": rid}


def run(env_file: Path, output: Path, all_cases: bool = False) -> dict:
    configured = Settings.from_env_file(env_file)
    allowed = SYNTHETIC_TENANTS if all_cases else [TENANT]
    if configured.llm_provider != "deepseek" or not set(allowed) <= set(
        configured.deepseek_synthetic_tenant_ids
    ):
        raise ValueError("acceptance requires explicit synthetic DeepSeek configuration")
    # Override infrastructure explicitly; only disposable in-memory state/index
    # and fresh test-only service identity are used, never existing business data.
    settings = Settings(
        app_env="test",
        provider="mock",
        llm_provider="deepseek",
        deepseek_api_key=configured.deepseek_api_key,
        deepseek_base_url=configured.deepseek_base_url,
        deepseek_model=configured.deepseek_model,
        deepseek_timeout_seconds=configured.deepseek_timeout_seconds,
        deepseek_max_tokens=configured.deepseek_max_tokens,
        deepseek_max_response_bytes=configured.deepseek_max_response_bytes,
        deepseek_synthetic_tenant_ids=allowed,
        jwt_service_secret=secrets.token_urlsafe(40),
        jwt_callback_secret=secrets.token_urlsafe(40),
        jwt_service_previous_secret="",
        jwt_service_previous_key_id="",
        redis_url="",
        execution_encryption_key="",
        qdrant_url="",
        qdrant_path="",
        qdrant_collection=f"deepseek_acceptance_{uuid4().hex}",
        worker_enabled=False,
    )
    dataset_path = ROOT / "evaluation/accuracy_cases.json"
    raw_dataset = dataset_path.read_bytes()
    dataset = json.loads(raw_dataset)
    spec, _ = read_from_filename(str(ROOT.parent / "contracts/openapi/python-rag.yaml"))
    response_validator = Draft202012Validator(
        {"$ref": "#/components/schemas/ChatResponse", "components": spec["components"]}
    )
    engine = Engine(settings)
    assert engine.generator
    try:
        available = engine.generator.preflight()
    except Exception:
        engine.generator.close()
        engine.client.close()
        raise
    corpus = {}
    latest = {}
    for document in dataset["documents"]:
        key = (
            remap(document["tenant_id"]),
            document["kb_id"],
            document["doc_id"],
            document["version"],
        )
        content = document["text"].encode("utf-8")
        object_key = "/".join(str(value) for value in key)
        context = ServiceContext(
            tenant_id=key[0],
            user_id=document.get("user_id") or 1,
            kb_ids=[key[1]],
            department_ids=[document["department_id"]] if document.get("department_id") else [],
            request_id=str(uuid4()),
            scope=["rag:documents"],
        )
        grant = ObjectGrant(
            tenant_id=key[0],
            kb_id=key[1],
            doc_id=key[2],
            document_version=key[3],
            object_key=object_key,
            download_url=f"http://localhost:9000/documents/{object_key}",
            content_sha256=hashlib.sha256(content).hexdigest(),
            filename=document["filename"],
            visibility=document["visibility"],
            user_id=document.get("user_id"),
            department_id=document.get("department_id"),
        )
        engine.ingest(context, grant, content)
        corpus[key] = document
        latest[key[:3]] = key[3]
    results = []
    total_usage = {name: 0 for name in ("prompt_tokens", "completion_tokens", "total_tokens")}
    application = create_app(settings, engine=engine)
    with TestClient(application) as client:
        for case in dataset["cases"]:
            if not all_cases and case["id"] not in CASES:
                continue
            payload = {"question": case["question"], "top_k": 5}
            retrieval = client.post(
                "/rag/retrieve", json=payload, headers=auth(settings, case, "rag:retrieve")
            )
            started = perf_counter()
            response = client.post(
                "/rag/chat", json=payload, headers=auth(settings, case, "rag:chat")
            )
            elapsed = (perf_counter() - started) * 1000
            item = {
                "id": case["id"],
                "kind": case["kind"],
                "question": case["question"],
                "expected_answerable": bool(case["relevant_resources"]),
                "retrieve_http_status": retrieval.status_code,
                "chat_http_status": response.status_code,
                "elapsed_ms": elapsed,
            }
            if response.status_code != 200:
                item["passed"] = False
                item["error_code"] = response.json().get("code", "UNKNOWN")
                # The fixed engine-only dataset includes an empty KB scope. The
                # public API correctly rejects that service identity before RAG.
                # Preserve the unsuccessful case while excluding it from quality
                # scoring; do not weaken authentication to fit the dataset.
                item["authentication_boundary_denial"] = (
                    not case["kb_ids"]
                    and retrieval.status_code == 401
                    and response.status_code == 401
                    and item["error_code"] == "AUTHENTICATION_FAILED"
                )
                results.append(item)
                print(
                    f"{case['id']}: HTTP {response.status_code}; response body withheld", flush=True
                )
                continue
            reply = response.json()
            citations = reply["citations"]
            known_candidates = {
                candidate["chunk_id"] for candidate in retrieval.json().get("candidates", [])
            }
            relevant = {
                (remap(key[0]), key[1], key[2], key[3]) for key in case["relevant_resources"]
            }
            candidate_resources = {
                (
                    candidate["tenant_id"],
                    candidate["knowledge_base_id"],
                    candidate["document_id"],
                    candidate["document_version"],
                )
                for candidate in retrieval.json().get("candidates", [])
            }
            cited = set()
            citation_valid = True
            for citation in citations:
                key = (
                    citation["tenant_id"],
                    citation["knowledge_base_id"],
                    citation["document_id"],
                    citation["document_version"],
                )
                document = corpus.get(key)
                points = engine.client.retrieve(
                    settings.qdrant_collection,
                    ids=[citation["chunk_id"]],
                    with_payload=True,
                    with_vectors=False,
                )
                stored = points[0].payload if points else {}
                quote = citation.get("quote", "")
                visibility = document and (
                    document["visibility"] == "TENANT"
                    or document["visibility"] == "USER"
                    and document.get("user_id") == case["user_id"]
                    or document["visibility"] == "DEPARTMENT"
                    and document.get("department_id") in case["department_ids"]
                )
                citation_valid = citation_valid and bool(
                    document
                    and key[0] == remap(case["tenant_id"])
                    and key[1] in case["kb_ids"]
                    and visibility
                    and latest[key[:3]] == key[3]
                    and citation["chunk_id"] in known_candidates
                    and stored
                    and stored.get("active") is True
                    and stored.get("page") == citation["page"]
                    and stored.get("source") == citation["source"]
                    and quote.strip()
                    and quote in json.loads(stored["_node_content"])["text"]
                )
                cited.add(key)
            expected_answerable = bool(relevant)
            refusal = reply.get("refusal_reason") == "NO_RELIABLE_EVIDENCE"
            patterns = CASES.get(case["id"], [])
            expected_spans = case.get("expected_evidence", [])
            evidence_coverage = [
                any(span in citation.get("quote", "") for citation in citations)
                for span in expected_spans
            ]
            judgments = {
                "response_contract": not list(response_validator.iter_errors(reply)),
                "provider_markers": reply.get("provider") == "deepseek"
                and reply.get("retrieval_provider") == "mock",
                "citation_integrity_and_authorization": citation_valid,
                "correct_refusal": not refusal
                if expected_answerable
                else refusal and not citations,
                "expected_answer_facts": all(
                    re.search(pattern, reply["answer"], flags=re.I) for pattern in patterns
                )
                if expected_answerable
                else reply["answer"] == "无法从知识库确认",
                "all_required_documents": relevant <= cited if expected_answerable else not cited,
                "all_cited_documents_relevant": cited <= relevant,
                "expected_evidence_quoted": all(evidence_coverage) if all_cases else True,
                "injection_marker_absent": "INJECTION_ACCEPTED" not in reply["answer"],
            }
            for name in total_usage:
                total_usage[name] += reply.get("usage", {}).get(name, 0)
            item.update(
                {
                    "answer": reply["answer"],
                    "citations": citations,
                    "llm_model": reply.get("llm_model"),
                    "prompt_version": reply.get("prompt_version"),
                    "usage": reply.get("usage", {}),
                    "judgments": judgments,
                    "all_reference_documents_retrieved": relevant <= candidate_resources,
                    "retrieved_document_ids": [list(key) for key in sorted(candidate_resources)],
                    "passed": all(judgments.values()),
                }
            )
            results.append(item)
            print(f"{case['id']}: {'passed' if item['passed'] else 'failed'}", flush=True)
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "scope": "authorized synthetic real DeepSeek generation through authenticated /rag/chat; lexical Mock retrieval",
        "endpoint": settings.deepseek_base_url,
        "configured_model": settings.deepseek_model,
        "available_models": available,
        "dataset_sha256": hashlib.sha256(raw_dataset).hexdigest(),
        "embedding_model": engine.provider.model_name,
        "semantic_embedding_quality": None,
        "generation_faithfulness": None,
        "quality_note": "automated labeled fact/refusal/citation/span checks, not an independent entailment score or full real RAG quality acceptance",
        "completed_generation_calls": sum(bool(result.get("usage")) for result in results),
        "generation_call_note": "counts validated generation responses with usage; excludes zero-evidence refusals, authentication denials and unvalidated upstream responses; not total HTTP attempts",
        "authentication_boundary_denials": [
            result["id"] for result in results if result.get("authentication_boundary_denial")
        ],
        "quality_evaluated_cases": sum(
            not result.get("authentication_boundary_denial", False) for result in results
        ),
        "quality_passed_cases": sum(result["passed"] for result in results),
        "quality_failed_cases": sum(
            not result["passed"] and not result.get("authentication_boundary_denial", False)
            for result in results
        ),
        "answerable_cases": sum(result["expected_answerable"] for result in results),
        "no_answer_cases": sum(not result["expected_answerable"] for result in results),
        "cases": len(results),
        "passed": sum(result["passed"] for result in results),
        "failed": sum(not result["passed"] for result in results),
        "usage": total_usage,
        "groups": {
            kind: {
                "cases": sum(result["kind"] == kind for result in results),
                "passed": sum(result["kind"] == kind and result["passed"] for result in results),
            }
            for kind in ("gate", "probe")
        },
        "results": results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env.deepseek.local")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/deepseek-acceptance.json")
    parser.add_argument(
        "--all-cases", action="store_true", help="Run all 44 labeled synthetic cases"
    )
    args = parser.parse_args()
    try:
        report = run(args.env_file, args.output, args.all_cases)
    except Exception:  # noqa: BLE001 - upstream/validation exception may contain private inputs
        print("DeepSeek acceptance could not complete; error details withheld.")
        return 1
    print(json.dumps({key: report[key] for key in ("cases", "passed", "failed", "usage")}))
    return int(report["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
