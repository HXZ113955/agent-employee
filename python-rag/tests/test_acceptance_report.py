"""Acceptance evidence must fail closed without echoing private report content."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.check_acceptance_report import REAL_METRICS, check_junit, check_quality, main


def write_junit(tmp_path, content, name="tests.xml"):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def write_quality(tmp_path, report, name="quality.json"):
    path = tmp_path / name
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def valid_quality():
    """Pure checker fixture, not a measured model-quality acceptance report."""
    return {
        "schema_version": 1,
        "safety_structure_status": "passed",
        "quality_status": "passed",
        "stage_acceptance": "passed",
        "summary": {
            "cases": 2,
            "quality_passed": 2,
            "quality_failed": 0,
            "security_violations": 0,
            "citation_errors": 0,
        },
        "results": [
            {
                "quality_passed": True,
                "judgments": {"evidence_verified": True, "irrelevant_check": None},
                "security_violations": [],
                "citation_errors": [],
            }
            for _ in range(2)
        ],
        "real_rag_quality": "passed",
        "retrieval_provider": "fixture-semantic-evaluator",
        "generation_provider": "fixture-generation-evaluator",
        **dict.fromkeys(REAL_METRICS, 0.95),
        "quality_thresholds": dict.fromkeys(REAL_METRICS, 0.9),
    }


def issue_codes(report):
    return {item["code"] for item in report["issues"]}


@pytest.mark.parametrize("kind", ["junit", "quality"])
@pytest.mark.parametrize("payload", [None, "", "   "])
def test_missing_and_empty_reports_fail_closed(tmp_path, kind, payload):
    path = tmp_path / "absent-or-empty-report"
    if payload is not None:
        path.write_text(payload, encoding="utf-8")
    result = check_junit(path) if kind == "junit" else check_quality(path)
    assert result["issues"]


@pytest.mark.parametrize(
    "payload, expected",
    [
        ("<not-junit/>", "junit_invalid_root"),
        ("<testsuites>", "junit_invalid_xml"),
        ("<testsuites/>", "junit_zero_tests"),
        ('<testsuite tests="3"><testcase/></testsuite>', "junit_summary_mismatch"),
        ('<testsuite tests="-1"><testcase/></testsuite>', "junit_summary_mismatch"),
        ('<testsuite tests="NaN"><testcase/></testsuite>', "junit_summary_mismatch"),
        ("<testsuites><testcase/></testsuites>", "junit_testcase_outside_suite"),
        ('<testsuite><testcase status="notrun"/></testsuite>', "junit_nonpassing_status"),
        (
            "<testsuite><testcase><failure/><error/></testcase></testsuite>",
            "junit_multiple_outcomes",
        ),
        (
            '<!DOCTYPE testsuite [<!ENTITY secret "private">]><testsuite/>',
            "junit_dtd_forbidden",
        ),
    ],
)
def test_invalid_or_inconsistent_junit_is_rejected(tmp_path, payload, expected):
    assert expected in issue_codes(check_junit(write_junit(tmp_path, payload)))


@pytest.mark.parametrize(
    "outcome, expected",
    [
        ('<skipped message="private-message"/>', "junit_skipped"),
        ('<skipped type="pytest.xfail" message="private-message"/>', "junit_xfail"),
        ('<failure message="private-message">private-body</failure>', "junit_failure"),
        ('<error message="private-message">private-body</error>', "junit_error"),
    ],
)
def test_nonpassing_testcases_are_rejected_without_private_content(tmp_path, outcome, expected):
    xml = f'<testsuite><testcase name="private-name">{outcome}</testcase></testsuite>'
    result = check_junit(write_junit(tmp_path, xml))
    assert expected in issue_codes(result)
    assert "private" not in json.dumps(result)
    assert result["counts"]["passed"] == 0


def test_valid_nested_and_namespaced_junit_uses_actual_case_counts(tmp_path):
    xml = """<testsuites xmlns="urn:junit" tests="2" failures="0" errors="0" skipped="0">
    <testsuite tests="2"><testsuite tests="1"><testcase/></testsuite><testcase/></testsuite>
    </testsuites>"""
    result = check_junit(write_junit(tmp_path, xml))
    assert not result["issues"]
    assert result["counts"] == {
        "tests": 2,
        "passed": 2,
        "skipped": 0,
        "xfail": 0,
        "failures": 0,
        "errors": 0,
    }


@pytest.mark.parametrize("outcome", ["failure", "error", "skipped"])
def test_junit_suite_level_nonpassing_outcomes_cannot_hide_behind_passing_case(tmp_path, outcome):
    path = write_junit(
        tmp_path, f"<testsuite><{outcome}>private-content</{outcome}><testcase/></testsuite>"
    )
    result = check_junit(path)
    assert "junit_outcome_outside_testcase" in issue_codes(result)
    assert "private-content" not in json.dumps(result)


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32"])
def test_junit_dtd_is_forbidden_for_non_utf8_input(tmp_path, encoding):
    path = tmp_path / "encoded-junit.xml"
    path.write_bytes(
        '<!DOCTYPE testsuite [<!ENTITY text "private-content">]>'
        "<testsuite><testcase/></testsuite>".encode(encoding)
    )
    result = check_junit(path)
    assert result["issues"]
    assert not result["counts"]["passed"]
    assert "private-content" not in json.dumps(result)


@pytest.mark.parametrize(
    "status_field", ["safety_structure_status", "quality_status", "stage_acceptance"]
)
@pytest.mark.parametrize("value", [None, "failed", "incomplete_mock_only", True])
def test_missing_or_failed_quality_status_is_rejected(tmp_path, status_field, value):
    report = valid_quality()
    report[status_field] = value
    assert "quality_status_not_passed" in issue_codes(
        check_quality(write_quality(tmp_path, report))
    )


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (
            lambda report: report.update(schema_version=2),
            "quality_schema_version_missing_or_unsupported",
        ),
        (lambda report: report.pop("summary"), "quality_summary_missing"),
        (lambda report: report.update(results=[]), "quality_results_missing_or_empty"),
        (lambda report: report["summary"].update(cases=0), "quality_zero_cases"),
        (lambda report: report["summary"].update(cases=3), "quality_summary_mismatch"),
        (lambda report: report["summary"].update(quality_failed=1), "quality_failed_count"),
        (lambda report: report["summary"].update(cases=True), "quality_invalid_count"),
        (
            lambda report: report["results"][0].update(quality_passed=False),
            "quality_case_not_passed",
        ),
        (
            lambda report: report["results"][0]["judgments"].update(evidence_verified=False),
            "quality_case_judgments_not_passed",
        ),
        (
            lambda report: report["results"][0].update(judgments={"all_unknown": None}),
            "quality_case_judgments_not_passed",
        ),
        (
            lambda report: report["results"][0].update(citation_errors=["private-content"]),
            "quality_case_errors_or_missing",
        ),
        (
            lambda report: report.update(production_acceptance=False),
            "quality_limited_acceptance_scope",
        ),
    ],
)
def test_passed_status_cannot_hide_incomplete_or_failed_evidence(tmp_path, mutate, expected):
    report = valid_quality()
    mutate(report)
    result = check_quality(write_quality(tmp_path, report))
    assert expected in issue_codes(result)
    assert "private-content" not in json.dumps(result)


@pytest.mark.parametrize("payload", ["not-json", "[]", "null", "{}"])
def test_invalid_or_empty_quality_json_is_rejected(tmp_path, payload):
    path = tmp_path / "quality.json"
    path.write_text(payload, encoding="utf-8")
    assert check_quality(path)["issues"]


@pytest.mark.parametrize(
    "replacement",
    [
        '"quality_status": "failed", "quality_status": "passed"',
        '"quality_status": "passed", "quality_status": "failed"',
    ],
)
def test_quality_duplicate_status_is_rejected_instead_of_using_last_value(tmp_path, replacement):
    path = tmp_path / "duplicate-quality.json"
    payload = json.dumps(valid_quality()).replace('"quality_status": "passed"', replacement)
    path.write_text(payload, encoding="utf-8")
    assert "quality_invalid_json" in issue_codes(check_quality(path, require_real_rag=True))


def test_quality_duplicate_nested_evidence_is_rejected(tmp_path):
    path = tmp_path / "duplicate-evidence.json"
    payload = json.dumps(valid_quality()).replace(
        '"evidence_verified": true', '"evidence_verified": false, "evidence_verified": true'
    )
    path.write_text(payload, encoding="utf-8")
    assert "quality_invalid_json" in issue_codes(check_quality(path, require_real_rag=True))


@pytest.mark.parametrize("field", REAL_METRICS)
@pytest.mark.parametrize("value", [None, True, "0.95", float("nan"), float("inf"), -0.1, 1.1])
def test_real_quality_requires_finite_actual_metrics(tmp_path, field, value):
    report = valid_quality()
    report[field] = value
    result = check_quality(write_quality(tmp_path, report), require_real_rag=True)
    assert "real_metric_missing_or_invalid" in issue_codes(result)


@pytest.mark.parametrize("field", REAL_METRICS)
@pytest.mark.parametrize("threshold", [None, 0, True, "0.9", float("nan"), -1, 2])
def test_real_quality_requires_defined_positive_thresholds(tmp_path, field, threshold):
    report = valid_quality()
    report["quality_thresholds"][field] = threshold
    result = check_quality(write_quality(tmp_path, report), require_real_rag=True)
    assert "real_threshold_missing_or_invalid" in issue_codes(result)


@pytest.mark.parametrize("field", REAL_METRICS)
def test_real_quality_metric_must_reach_its_frozen_threshold(tmp_path, field):
    report = valid_quality()
    report[field] = 0.89
    assert "real_metric_below_threshold" in issue_codes(
        check_quality(write_quality(tmp_path, report), require_real_rag=True)
    )


@pytest.mark.parametrize(
    "field",
    ["retrieval_provider", "generation_provider", "provider", "embedding_model", "reranker_model"],
)
@pytest.mark.parametrize(
    "value", ["mock-char-hash-v1", "FAKE-provider", "stub", "not_evaluated", "", None]
)
def test_real_quality_rejects_mock_or_missing_provider_markers(tmp_path, field, value):
    report = valid_quality()
    report[field] = value
    assert "real_provider_missing_or_mock" in issue_codes(
        check_quality(write_quality(tmp_path, report), require_real_rag=True)
    )


def test_existing_mock_report_cannot_pass_by_only_changing_status(tmp_path):
    report = valid_quality()
    report.update(
        provider="mock-char-hash-v1",
        semantic_model_quality=None,
        semantic_recall=None,
        generation_faithfulness=None,
        real_rag_quality="not_evaluated",
    )
    assert check_quality(write_quality(tmp_path, report), require_real_rag=True)["issues"]


def test_real_quality_missing_status_and_thresholds_is_rejected(tmp_path):
    report = valid_quality()
    report.pop("real_rag_quality")
    report.pop("quality_thresholds")
    codes = issue_codes(check_quality(write_quality(tmp_path, report), require_real_rag=True))
    assert {"real_rag_not_passed", "real_quality_thresholds_missing"} <= codes


def test_cli_junit_only_is_a_valid_test_slice(tmp_path, capsys):
    path = write_junit(tmp_path, "<testsuite><testcase/></testsuite>")
    assert main(["--junit", str(path), "--require-no-skips", "--require-no-xfail"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["passed"] is True and output["scope"] == "report_consistency_only"
    assert output["require_real_rag"] is False


@pytest.mark.parametrize("argv", [[], ["--require-real-rag"]])
def test_cli_no_evidence_never_passes(argv, capsys):
    assert main(argv) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False


def test_real_cli_requires_both_kinds_of_report(tmp_path, capsys):
    junit = write_junit(tmp_path, "<testsuite><testcase/></testsuite>")
    quality = write_quality(tmp_path, valid_quality())
    for args in (["--junit", str(junit)], ["--quality", str(quality)]):
        assert main(args + ["--require-real-rag"]) == 1
        assert json.loads(capsys.readouterr().out)["passed"] is False


def test_valid_multi_report_combination_passes_with_all_evidence(tmp_path, capsys):
    junit = write_junit(tmp_path, "<testsuite><testcase/></testsuite>")
    quality = write_quality(tmp_path, valid_quality())
    second = write_quality(tmp_path, deepcopy(valid_quality()), "second-quality.json")
    args = ["--junit", str(junit), "--quality", str(quality), "--quality", str(second)]
    assert main(args + ["--require-real-rag"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["passed"] is True
    assert len(output["reports"]) == 3


def test_a_single_bad_report_fails_the_combination_without_leaking_messages(tmp_path, capsys):
    junit = write_junit(tmp_path, "<testsuite><testcase/></testsuite>")
    failed = write_junit(
        tmp_path,
        '<testsuite><testcase name="supplier-api-key"><failure>secret</failure></testcase></testsuite>',
        "failing.xml",
    )
    quality = write_quality(tmp_path, valid_quality())
    args = ["--junit", str(junit), "--junit", str(failed), "--quality", str(quality)]
    assert main(args + ["--require-real-rag"]) == 1
    output = capsys.readouterr().out
    assert "secret" not in output and "supplier-api-key" not in output
    assert json.loads(output)["reports"][1]["issues"]


def test_module_entrypoint_returns_nonzero_for_missing_evidence(tmp_path):
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.check_acceptance_report",
            "--junit",
            str(tmp_path / "absent"),
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 1
    assert json.loads(process.stdout)["passed"] is False
    assert not process.stderr
