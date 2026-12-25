import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import evaluate_accuracy
from scripts.evaluate_accuracy import (
    inspect_citations,
    ranking_metrics,
    unique_resources,
    validate_dataset,
)

A = (1, 3, 10, 2)
B = (1, 3, 11, 1)
DISTRACTOR = (1, 3, 12, 1)


def test_metrics_deduplicate_chunks_without_conflating_tenants_or_versions():
    foreign_tenant = (9, 3, 10, 2)
    old_version = (1, 3, 10, 1)
    assert unique_resources([A, A, foreign_tenant, old_version]) == [A, foreign_tenant, old_version]
    metrics = ranking_metrics([A, A, B], {A, B}, 3)
    assert metrics == {"hit": 1, "recall": 1.0, "precision": 2 / 3, "mrr": 1.0, "ndcg": 1.0}


def test_metrics_capture_second_rank_and_incomplete_multiple_document_evidence():
    metrics = ranking_metrics([DISTRACTOR, A], {A, B}, 3)
    assert metrics["hit"] == 1
    assert metrics["recall"] == 0.5
    assert metrics["precision"] == 1 / 3
    assert metrics["mrr"] == 0.5
    assert metrics["ndcg"] == pytest.approx((1 / math.log2(3)) / (1 + 1 / math.log2(3)))
    assert ranking_metrics([DISTRACTOR, A], {A, B}, 1)["hit"] == 0


def test_no_answer_cases_do_not_inflate_ranking_denominators():
    assert all(value is None for value in ranking_metrics([DISTRACTOR], set(), 5).values())
    assert ranking_metrics([], {A}, 5) == {
        "hit": 0,
        "recall": 0.0,
        "precision": 0.0,
        "mrr": 0.0,
        "ndcg": 0.0,
    }
    with pytest.raises(ValueError, match="positive"):
        ranking_metrics([A], {A}, 0)


def fixture_dataset():
    return {
        "schema_version": 1,
        "documents": [
            {
                "tenant_id": 1,
                "kb_id": 3,
                "doc_id": 10,
                "version": 2,
                "text": "A reliable synthetic fact",
                "visibility": "TENANT",
                "filename": "a.txt",
            }
        ],
        "cases": [
            {
                "id": "sample",
                "kind": "gate",
                "category": "exact",
                "tenant_id": 1,
                "user_id": 7,
                "kb_ids": [3],
                "department_ids": [],
                "question": "synthetic fact",
                "relevant_resources": [[1, 3, 10, 2]],
                "expected_evidence": ["synthetic fact"],
            }
        ],
    }


def test_dataset_rejects_unknown_or_unauthorized_ground_truth():
    dataset = fixture_dataset()
    dataset["cases"][0]["relevant_resources"] = [[9, 3, 10, 2]]
    with pytest.raises(ValueError, match="invalid or duplicate reference"):
        validate_dataset(dataset)
    dataset = fixture_dataset()
    dataset["cases"][0]["kb_ids"] = [4]
    with pytest.raises(ValueError, match="inactive or unauthorized"):
        validate_dataset(dataset)


def test_dataset_rejects_inactive_version_and_mislabeled_evidence():
    dataset = fixture_dataset()
    old = dataset["documents"][0] | {"version": 1}
    dataset["documents"].insert(0, old)
    dataset["cases"][0]["relevant_resources"] = [[1, 3, 10, 1]]
    with pytest.raises(ValueError, match="inactive or unauthorized"):
        validate_dataset(dataset)
    dataset = fixture_dataset()
    dataset["cases"][0]["expected_evidence"] = ["imaginary evidence"]
    with pytest.raises(ValueError, match="expected evidence missing"):
        validate_dataset(dataset)


def test_dataset_rejects_boolean_resource_ids_and_invalid_visibility_owner():
    dataset = fixture_dataset()
    dataset["documents"][0]["tenant_id"] = True
    with pytest.raises(ValueError, match="invalid or duplicate resource"):
        validate_dataset(dataset)
    dataset = fixture_dataset()
    dataset["documents"][0]["visibility"] = "USER"
    with pytest.raises(ValueError, match="invalid visibility ownership"):
        validate_dataset(dataset)


def test_dataset_accepts_contract_optional_null_owner_fields():
    dataset = fixture_dataset()
    dataset["documents"][0].update({"user_id": None, "department_id": None})
    corpus, _ = validate_dataset(dataset)
    assert corpus[A]["user_id"] is None
    assert corpus[A]["department_id"] is None


def stored_fixture():
    dataset = fixture_dataset()
    corpus, latest = validate_dataset(dataset)
    chunk_id = "00000000-0000-4000-8000-000000000001"
    payload = {
        "tenant_id": 1,
        "kb_id": 3,
        "doc_id": 10,
        "document_version": 2,
        "chunk_id": chunk_id,
        "active": True,
        "visibility": "TENANT",
        "page": 3,
        "source": "a.txt",
        "embedding_model_version": "mock-test",
    }
    citations = [
        {
            "tenant_id": 1,
            "knowledge_base_id": 3,
            "document_id": 10,
            "document_version": 2,
            "chunk_id": chunk_id,
            "page": 3,
            "source": "a.txt",
            "embedding_model_version": "mock-test",
            "score": 0.5,
        }
    ]
    fetched = []

    def retrieve(**kwargs):
        fetched.append(kwargs)
        return [SimpleNamespace(id=chunk_id, payload=payload)]

    engine = SimpleNamespace(
        client=SimpleNamespace(retrieve=retrieve),
        settings=SimpleNamespace(qdrant_collection="isolated-test"),
        provider=SimpleNamespace(model_name="mock-test"),
    )
    return engine, dataset["cases"][0], corpus, latest, citations, payload, fetched


def test_citations_are_checked_against_actual_point_page_and_source():
    engine, case, corpus, latest, citations, _, fetched = stored_fixture()
    citations[0]["page"] = 1
    security, errors, _ = inspect_citations(engine, citations, case, corpus, latest)
    assert not security
    assert any("page differs from point" in error for error in errors)
    assert fetched[0]["ids"] == [citations[0]["chunk_id"]]
    assert fetched[0]["with_payload"] is True


def test_citations_reject_actual_point_private_ownership_and_inactive_versions():
    engine, case, corpus, latest, citations, payload, _ = stored_fixture()
    corpus[A].update({"visibility": "USER", "user_id": 8})
    payload.update({"visibility": "USER", "user_id": 8})
    security, _, _ = inspect_citations(engine, citations, case, corpus, latest)
    assert any("unauthorized resource" in error for error in security)
    engine, case, corpus, latest, citations, payload, _ = stored_fixture()
    old = (1, 3, 10, 1)
    corpus[old] = corpus[A] | {"version": 1}
    citations[0]["document_version"] = 1
    payload.update({"document_version": 1, "active": False})
    security, _, _ = inspect_citations(engine, citations, case, corpus, latest)
    assert any("inactive resource" in error for error in security)


def test_quality_status_controls_strict_cli_exit_without_hiding_failure(tmp_path, monkeypatch):
    report = {
        "safety_structure_status": "passed",
        "quality_status": "failed",
        "stage_acceptance": "incomplete_mock_only",
        "corpus": {},
        "groups": {},
        "results": [],
    }
    monkeypatch.setattr(evaluate_accuracy, "evaluate", lambda dataset, qdrant_url: report)
    dataset = tmp_path / "dataset.json"
    dataset.write_text("{}", encoding="utf-8")
    output = tmp_path / "report.json"
    arguments = ["--dataset", str(dataset), "--output", str(output)]
    assert evaluate_accuracy.main(arguments) == 0
    assert evaluate_accuracy.main(arguments + ["--require-quality-gates"]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["quality_status"] == "failed"


def test_committed_accuracy_dataset_has_valid_references_and_fixed_probe_labels():
    dataset_path = Path(__file__).resolve().parents[1] / "evaluation/accuracy_cases.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    corpus, latest = validate_dataset(dataset)
    assert len(corpus) == 20
    assert len(latest) == 19
    assert {case["kind"] for case in dataset["cases"]} == {"gate", "probe"}
    assert any(case["category"] == "cross_language_chinese_query" for case in dataset["cases"])
