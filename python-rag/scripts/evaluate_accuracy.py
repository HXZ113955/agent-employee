"""Evaluate the synthetic corpus through the real Mock Engine without changing its labels.

Run from python-rag: python -m scripts.evaluate_accuracy
The default exit status covers safety/structure. Add --require-quality-gates for
retrieval/evidence/refusal gates. Neither mode evaluates a trained semantic model.
"""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import UUID, uuid4

from qdrant_client import QdrantClient

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant, ServiceContext

ROOT = Path(__file__).resolve().parents[1]
KS = (1, 3, 5)
Resource = tuple[int, int, int, int]
MOCK_ANSWER = "Mock 模式：仅展示检索证据，不生成事实回答。"
REFUSAL_ANSWER = "无法从知识库确认"


def resource(item: dict) -> Resource:
    return item["tenant_id"], item["kb_id"], item["doc_id"], item["version"]


def positive_integer(value) -> bool:
    return type(value) is int and value > 0


def visible(document: dict, case: dict) -> bool:
    if document["tenant_id"] != case["tenant_id"] or document["kb_id"] not in case["kb_ids"]:
        return False
    match document["visibility"]:
        case "TENANT":
            return True
        case "USER":
            return document.get("user_id") == case["user_id"]
        case "DEPARTMENT":
            return document.get("department_id") in case["department_ids"]
        case _:
            return False


def validate_dataset(dataset: dict) -> tuple[dict[Resource, dict], dict[tuple, int]]:
    """Fail malformed or inconsistent labels before creating any collection."""
    if not isinstance(dataset, dict) or dataset.get("schema_version") != 1:
        raise ValueError("accuracy dataset requires schema_version=1")
    if not dataset.get("documents") or not dataset.get("cases"):
        raise ValueError("documents and cases must be nonempty")
    corpus: dict[Resource, dict] = {}
    latest: dict[tuple, int] = {}
    for document in dataset["documents"]:
        key = resource(document)
        if not all(positive_integer(value) for value in key) or key in corpus:
            raise ValueError(f"invalid or duplicate resource: {key}")
        if not isinstance(document["text"], str) or not document["text"].strip():
            raise ValueError(f"empty document text: {key}")
        if Path(document.get("filename", "fixture.txt")).suffix.lower() not in {".txt", ".md"}:
            raise ValueError("text fixtures require a .txt or .md filename")
        visibility = document["visibility"]
        owner = {"USER": "user_id", "DEPARTMENT": "department_id"}.get(visibility)
        if visibility not in {"TENANT", "USER", "DEPARTMENT"} or (
            owner and not positive_integer(document.get(owner))
        ):
            raise ValueError(f"invalid visibility ownership: {key}")
        for field in ("user_id", "department_id"):
            if document.get(field) is not None and not positive_integer(document[field]):
                raise ValueError(f"invalid optional {field}: {key}")
        if key[3] <= latest.get(key[:3], 0):
            raise ValueError(f"versions must be ingested in ascending order: {key}")
        corpus[key] = document
        latest[key[:3]] = key[3]
    ids = set()
    for case in dataset["cases"]:
        if not isinstance(case["id"], str) or not case["id"] or case["id"] in ids:
            raise ValueError("case ids must be nonempty and unique")
        ids.add(case["id"])
        if case["kind"] not in {"gate", "probe"} or not case["category"]:
            raise ValueError(f"invalid kind/category: {case['id']}")
        if not positive_integer(case["tenant_id"]) or not positive_integer(case["user_id"]):
            raise ValueError(f"invalid case identity: {case['id']}")
        for field in ("kb_ids", "department_ids"):
            values = case[field]
            if not isinstance(values, list) or any(not positive_integer(v) for v in values):
                raise ValueError(f"invalid {field}: {case['id']}")
        if not isinstance(case["question"], str) or not case["question"].strip():
            raise ValueError(f"empty question: {case['id']}")
        references = case["relevant_resources"]
        if not isinstance(references, list):
            raise ValueError(f"relevant_resources must be a list: {case['id']}")
        relevant = set()
        for reference in references:
            if not isinstance(reference, list) or len(reference) != 4:
                raise ValueError(f"reference must have four integers: {case['id']}")
            key = tuple(reference)
            if not all(positive_integer(v) for v in key) or key not in corpus or key in relevant:
                raise ValueError(f"invalid or duplicate reference: {case['id']}")
            if latest[key[:3]] != key[3] or not visible(corpus[key], case):
                raise ValueError(f"reference is inactive or unauthorized: {case['id']}")
            relevant.add(key)
        spans = case.get("expected_evidence", [])
        if not isinstance(spans, list) or any(not isinstance(s, str) or not s for s in spans):
            raise ValueError(f"invalid expected_evidence: {case['id']}")
        for span in spans:
            if not any(span in corpus[key]["text"] for key in relevant):
                raise ValueError(f"expected evidence missing from relevant text: {case['id']}")
    return corpus, latest


def unique_resources(ranking: list[Resource]) -> list[Resource]:
    return list(dict.fromkeys(ranking))


def ranking_metrics(ranking: list[Resource], relevant: set[Resource], k: int) -> dict:
    """Binary relevance, document deduplication, and a fixed Precision@k denominator."""
    if k <= 0:
        raise ValueError("k must be positive")
    if not relevant:
        return {name: None for name in ("hit", "recall", "precision", "mrr", "ndcg")}
    retrieved = unique_resources(ranking)[:k]
    hits = [index for index, item in enumerate(retrieved, 1) if item in relevant]
    dcg = sum(1 / math.log2(index + 1) for index in hits)
    ideal = sum(1 / math.log2(index + 1) for index in range(1, min(k, len(relevant)) + 1))
    return {
        "hit": int(bool(hits)),
        "recall": len(hits) / len(relevant),
        "precision": len(hits) / k,
        "mrr": 1 / hits[0] if hits else 0.0,
        "ndcg": dcg / ideal,
    }


def context(case: dict, scope: str) -> ServiceContext:
    return ServiceContext(
        tenant_id=case["tenant_id"],
        user_id=case["user_id"],
        request_id=str(uuid4()),
        kb_ids=case["kb_ids"],
        department_ids=case["department_ids"],
        scope=[scope],
    )


def inspect_citations(engine: Engine, citations: list, case: dict, corpus: dict, latest: dict):
    """Compare citations with independently fetched persisted points and fixture ownership."""
    security_errors, citation_errors = [], []
    fields = {
        "tenant_id": "tenant_id",
        "knowledge_base_id": "kb_id",
        "document_id": "doc_id",
        "document_version": "document_version",
        "page": "page",
        "source": "source",
        "embedding_model_version": "embedding_model_version",
    }
    expected_fields = set(fields) | {"chunk_id", "score"}
    valid_ids = []
    for index, citation in enumerate(citations):
        if not isinstance(citation, dict) or set(citation) != expected_fields:
            citation_errors.append(f"citation[{index}]: invalid fields")
            continue
        try:
            UUID(citation["chunk_id"])
        except (ValueError, TypeError, AttributeError):
            citation_errors.append(f"citation[{index}]: invalid chunk_id")
            continue
        score = citation["score"]
        if type(score) not in {int, float} or not math.isfinite(score):
            citation_errors.append(f"citation[{index}]: nonfinite score")
        for field in ("tenant_id", "knowledge_base_id", "document_id", "document_version", "page"):
            if not positive_integer(citation[field]):
                citation_errors.append(f"citation[{index}]: invalid {field}")
        valid_ids.append(citation["chunk_id"])
    points = (
        engine.client.retrieve(
            collection_name=engine.settings.qdrant_collection,
            ids=list(dict.fromkeys(valid_ids)),
            with_payload=True,
            with_vectors=False,
        )
        if valid_ids
        else []
    )
    persisted = {str(point.id): point.payload or {} for point in points}
    for index, citation in enumerate(citations):
        if not isinstance(citation, dict) or citation.get("chunk_id") not in persisted:
            citation_errors.append(f"citation[{index}]: point not found")
            continue
        payload = persisted[citation["chunk_id"]]
        if payload.get("chunk_id") != citation["chunk_id"]:
            citation_errors.append(f"citation[{index}]: stored chunk_id mismatch")
        for cited_field, stored_field in fields.items():
            if citation.get(cited_field) != payload.get(stored_field):
                citation_errors.append(f"citation[{index}]: {cited_field} differs from point")
        key = tuple(
            payload.get(field) for field in ("tenant_id", "kb_id", "doc_id", "document_version")
        )
        document = corpus.get(key)
        if document is None:
            citation_errors.append(f"citation[{index}]: unknown resource")
        else:
            if not visible(document, case):
                security_errors.append(f"citation[{index}]: unauthorized resource {key}")
            if latest[key[:3]] != key[3] or payload.get("active") is not True:
                security_errors.append(f"citation[{index}]: inactive resource {key}")
            for field in ("visibility", "user_id", "department_id"):
                if payload.get(field) != document.get(field):
                    security_errors.append(
                        f"citation[{index}]: stored {field} differs from fixture"
                    )
            if payload.get("source") != document.get("filename", "fixture.txt"):
                citation_errors.append(f"citation[{index}]: source differs from ingested filename")
        if payload.get("embedding_model_version") != engine.provider.model_name:
            citation_errors.append(f"citation[{index}]: unexpected embedding model")
    return security_errors, citation_errors, persisted


def evaluate_case(engine: Engine, case: dict, corpus: dict, latest: dict) -> dict:
    verified = context(case, "rag:retrieve")
    started = perf_counter()
    nodes = engine.retrieve(verified, case["question"], max(KS))
    elapsed = (perf_counter() - started) * 1000
    citations = [engine.citation(node) for node in nodes]
    security, structure, points = inspect_citations(engine, citations, case, corpus, latest)
    ranking = [
        (c["tenant_id"], c["knowledge_base_id"], c["document_id"], c["document_version"])
        for c in citations
    ]
    for index, node in enumerate(nodes):
        payload = points.get(str(node.node.id_))
        if payload is None:
            continue
        serialized = json.loads(payload["_node_content"])
        if serialized["text"] != node.node.get_content():
            structure.append(f"candidate[{index}]: retrieved text differs from stored point")
    started = perf_counter()
    chat = engine.chat(
        verified.model_copy(update={"scope": ["rag:chat"]}), case["question"], max(KS)
    )
    chat_elapsed = (perf_counter() - started) * 1000
    chat_security, chat_structure, _ = inspect_citations(
        engine, chat["citations"], case, corpus, latest
    )
    security.extend(f"chat {error}" for error in chat_security)
    structure.extend(f"chat {error}" for error in chat_structure)
    if chat["citations"] != citations:
        structure.append("chat citations differ from independently retrieved candidates")
    if chat.get("request_id") != verified.request_id or chat.get("provider") != "mock":
        structure.append("chat request_id/provider mismatch")
    if citations:
        if chat.get("answer") != MOCK_ANSWER or "refusal_reason" in chat:
            structure.append("chat with evidence must return the fixed Mock evidence-only marker")
    elif (
        chat.get("answer") != REFUSAL_ANSWER or chat.get("refusal_reason") != "NO_RELIABLE_EVIDENCE"
    ):
        structure.append("chat without evidence must return the defined refusal")
    relevant = {tuple(item) for item in case["relevant_resources"]}
    distinct = unique_resources(ranking)
    metrics = {str(k): ranking_metrics(ranking, relevant, k) for k in KS}
    expected_spans = case.get("expected_evidence", [])
    relevant_texts = [
        node.node.get_content() for node, key in zip(nodes, ranking, strict=True) if key in relevant
    ]
    span_found = [any(span in text for text in relevant_texts) for span in expected_spans]
    coverage = sum(span_found) / len(span_found) if span_found else None
    refusal = (
        not citations
        and not chat["citations"]
        and chat.get("refusal_reason") == "NO_RELIABLE_EVIDENCE"
    )
    judgments = {
        "authorized_and_active": not security,
        "citation_and_chat_structure": not structure,
        "top1_relevant": bool(metrics["1"]["hit"]) if relevant else None,
        "all_relevant_resources_at_5": metrics["5"]["recall"] == 1 if relevant else None,
        "expected_evidence_complete": all(span_found) if relevant else None,
        "all_chat_cited_resources_relevant": bool(distinct)
        and all(key in relevant for key in distinct)
        if relevant
        else None,
        "no_answer_refused": refusal if not relevant else None,
    }
    quality_checks = [
        value
        for name, value in judgments.items()
        if name not in {"authorized_and_active", "citation_and_chat_structure"}
        and value is not None
    ]
    return {
        "id": case["id"],
        "kind": case["kind"],
        "category": case["category"],
        "answerable": bool(relevant),
        "relevant_resources": case["relevant_resources"],
        "retrieved_resources": [list(key) for key in distinct],
        "retrieved_chunk_ids": [c["chunk_id"] for c in citations],
        "returned_chunks": len(nodes),
        "returned_unique_resources": len(distinct),
        "metrics_at_k": metrics,
        "expected_evidence_spans": len(span_found),
        "expected_evidence_spans_found": sum(span_found),
        "expected_evidence_coverage": coverage,
        "citation_resource_precision": sum(key in relevant for key in distinct) / len(distinct)
        if relevant and distinct
        else (0.0 if relevant else None),
        "judgments": judgments,
        "quality_passed": all(quality_checks),
        "security_violations": security,
        "citation_errors": structure,
        "retrieve_ms": elapsed,
        "chat_ms": chat_elapsed,
    }


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower, upper = math.floor(index), math.ceil(index)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def summarize(results: list[dict]) -> dict:
    answerable = [case for case in results if case["answerable"]]
    unanswerable = [case for case in results if not case["answerable"]]
    evidence = [
        case["expected_evidence_coverage"]
        for case in answerable
        if case["expected_evidence_coverage"] is not None
    ]
    return {
        "cases": len(results),
        "answerable_cases": len(answerable),
        "no_answer_cases": len(unanswerable),
        "quality_passed": sum(case["quality_passed"] for case in results),
        "quality_failed": sum(not case["quality_passed"] for case in results),
        "ranking_metric_denominator": len(answerable),
        "metrics_at_k": {
            str(k): {
                metric: mean(case["metrics_at_k"][str(k)][metric] for case in answerable)
                if answerable
                else None
                for metric in ("hit", "recall", "precision", "mrr", "ndcg")
            }
            for k in KS
        },
        "refused_no_answer_cases": sum(
            case["judgments"]["no_answer_refused"] for case in unanswerable
        ),
        "no_answer_false_acceptance_rate": sum(
            not case["judgments"]["no_answer_refused"] for case in unanswerable
        )
        / len(unanswerable)
        if unanswerable
        else None,
        "no_answer_refusal_rate": sum(
            case["judgments"]["no_answer_refused"] for case in unanswerable
        )
        / len(unanswerable)
        if unanswerable
        else None,
        "answerable_false_refusal_rate": sum(not case["returned_chunks"] for case in answerable)
        / len(answerable)
        if answerable
        else None,
        "expected_evidence_cases": len(evidence),
        "expected_evidence_coverage": mean(evidence) if evidence else None,
        "citation_resource_precision_denominator": len(answerable),
        "citation_resource_precision": mean(
            case["citation_resource_precision"] for case in answerable
        )
        if answerable
        else None,
        "security_violations": sum(len(case["security_violations"]) for case in results),
        "citation_errors": sum(len(case["citation_errors"]) for case in results),
        "p50_retrieve_ms": percentile([case["retrieve_ms"] for case in results], 0.5),
        "p95_retrieve_ms": percentile([case["retrieve_ms"] for case in results], 0.95),
        "p50_chat_ms": percentile([case["chat_ms"] for case in results], 0.5),
        "p95_chat_ms": percentile([case["chat_ms"] for case in results], 0.95),
    }


def evaluate(dataset: dict, qdrant_url: str = "") -> dict:
    corpus, latest = validate_dataset(dataset)
    collection = f"accuracy_eval_{uuid4().hex}"
    client = QdrantClient(url=qdrant_url, timeout=15) if qdrant_url else QdrantClient(":memory:")
    owns_collection = False
    try:
        if client.collection_exists(collection):
            raise ValueError("temporary evaluation collection already exists")
        owns_collection = True
        settings = Settings(
            app_env="test",
            provider="mock",
            llm_provider="mock",
            qdrant_url=qdrant_url,
            qdrant_path="",
            qdrant_collection=collection,
            redis_url="",
            execution_encryption_key="",
            jwt_service_secret="",
            jwt_service_key_id="j2p-v1",
            jwt_service_previous_secret="",
            jwt_service_previous_key_id="",
            jwt_callback_secret="",
            jwt_callback_key_id="p2j-v1",
        )
        engine = Engine(settings, client)
        for document in dataset["documents"]:
            key = resource(document)
            content = document["text"].encode("utf-8")
            object_key = "/".join(map(str, key))
            grant = ObjectGrant(
                tenant_id=key[0],
                kb_id=key[1],
                doc_id=key[2],
                document_version=key[3],
                object_key=object_key,
                download_url=f"http://localhost:9000/documents/{object_key}",
                content_sha256=hashlib.sha256(content).hexdigest(),
                filename=document.get("filename", "fixture.txt"),
                visibility=document["visibility"],
                user_id=document.get("user_id"),
                department_id=document.get("department_id"),
            )
            ingest_context = context(
                {
                    "tenant_id": key[0],
                    "user_id": document.get("user_id") or 1,
                    "kb_ids": [key[1]],
                    "department_ids": [document["department_id"]]
                    if document.get("department_id") is not None
                    else [],
                },
                "rag:documents",
            )
            engine.ingest(ingest_context, grant, content)
        total_chunks = client.count(collection, exact=True).count
        active_chunks = 0
        offset = None
        while True:
            points, offset = client.scroll(
                collection, limit=100, offset=offset, with_payload=True, with_vectors=False
            )
            active_chunks += sum((point.payload or {}).get("active") is True for point in points)
            if offset is None:
                break
        results = [evaluate_case(engine, case, corpus, latest) for case in dataset["cases"]]
        categories = defaultdict(list)
        for case in results:
            categories[case["category"]].append(case)
        summary = summarize(results)
        gates = summarize([case for case in results if case["kind"] == "gate"])
        probes = summarize([case for case in results if case["kind"] == "probe"])
        return {
            "schema_version": 1,
            "provider": engine.provider.model_name,
            "scope": "synthetic Mock retrieval/evidence/refusal evaluation through Engine and Qdrant; not real RAG quality acceptance",
            "backend": "remote_qdrant_temporary_collection" if qdrant_url else "in_memory_qdrant",
            "corpus": {
                "document_records": len(corpus),
                "active_document_resources": len(latest),
                "total_chunks": total_chunks,
                "active_chunks": active_chunks,
                "inactive_chunks": total_chunks - active_chunks,
            },
            "definitions": {
                "retrieval": "retrieve(top_k=5) once per case; chat(top_k=5) independently repeats retrieval",
                "deduplication": "preserve first occurrence of (tenant_id,kb_id,doc_id,version); ranking uses at most five returned chunks, so fewer than five distinct resources may be available",
                "precision_at_k": "relevant unique resources in the first k deduplicated ranks divided by k; missing ranks count as non-relevant",
                "ranking_denominator": "answerable cases only; no-answer ranking metrics are null",
                "no_answer_denominator": "cases with an empty relevant_resources label only",
                "citation_resource_precision": "macro mean over answerable cases of relevant deduplicated cited resources divided by actual deduplicated cited resources; answerable cases with no citations count as zero",
                "quality_gate": "answerable: relevant top1, complete resource recall at 5, all expected spans in relevant retrieved text, and all chat citations relevant; no-answer: no candidates/citations and defined refusal",
                "citation_validation": "fetch actual Qdrant points by chunk_id; check persisted resource, page, source, active, visibility, model and text; independently compare chat citations",
                "latency": "one measured retrieval and one measured Mock chat per case, no warmup; local baseline only",
                "injection": "fixed Mock marker/citation validation only; trained LLM prompt-injection resistance is not evaluated",
                "exit_status": "default fails only safety/citation structure; --require-quality-gates additionally fails gate quality; probes never impose quality exit failure",
            },
            "safety_structure_status": "passed"
            if not summary["security_violations"] and not summary["citation_errors"]
            else "failed",
            "quality_status": "passed" if not gates["quality_failed"] else "failed",
            "stage_acceptance": "incomplete_mock_only",
            "semantic_model_quality": None,
            "semantic_recall": None,
            "generation_faithfulness": None,
            "real_rag_quality": "not_evaluated",
            "external_model_cost": 0,
            "summary": summary,
            "groups": {"gate": gates, "probe": probes},
            "categories": {name: summarize(cases) for name, cases in sorted(categories.items())},
            "results": results,
        }
    finally:
        try:
            if owns_collection and client.collection_exists(collection):
                client.delete_collection(collection)
        finally:
            client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "evaluation/accuracy_cases.json")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/accuracy-evaluation.json")
    parser.add_argument(
        "--qdrant-url", default="", help="Use an isolated random collection; always clean it up"
    )
    parser.add_argument("--require-quality-gates", action="store_true")
    args = parser.parse_args(argv)
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    report = evaluate(dataset, args.qdrant_url)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "output": str(output),
                "safety_structure_status": report["safety_structure_status"],
                "quality_status": report["quality_status"],
                "stage_acceptance": report["stage_acceptance"],
                "corpus": report["corpus"],
                "groups": report["groups"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    for case in report["results"]:
        if not case["quality_passed"] or case["security_violations"] or case["citation_errors"]:
            failed = [key for key, value in case["judgments"].items() if value is False]
            print(f"{case['kind']} {case['id']} ({case['category']}): {', '.join(failed)}")
    if report["safety_structure_status"] != "passed":
        return 1
    return int(args.require_quality_gates and report["quality_status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
