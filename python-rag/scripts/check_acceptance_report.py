"""Fail closed when supplied acceptance evidence is missing, incomplete or failing.

This reader never runs tests or models and never reads application configuration.
JUnit-only use checks a test slice; it does not assert complete backend acceptance.
--require-real-rag requires JUnit and quality evidence. Quality schema_version=1
uses passed safety_structure_status/quality_status/stage_acceptance, summary counts,
and nonempty results with quality_passed, judgments and empty error lists.
Real RAG additionally needs passed real_rag_quality, non-Mock retrieval_provider
and generation_provider, three finite unit metrics and positive lower bounds in
quality_thresholds: semantic_model_quality, semantic_recall, generation_faithfulness.
Thresholds must come from the independently frozen evaluation contract. This reader
checks report consistency, not the authenticity or approval of those thresholds.
"""

import argparse
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, TypeGuard

MAX_REPORT_BYTES = 32 * 1024 * 1024
REAL_METRICS = ("semantic_model_quality", "semantic_recall", "generation_faithfulness")
Issue = dict[str, str | int]


class DtdForbidden(ValueError):
    pass


class NoDtdTreeBuilder(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise DtdForbidden


def issue(code: str, **context: str | int) -> Issue:
    """Only caller-defined codes/fields and ordinal indexes are safe to output."""
    return {"code": code, **context}


def read_report(path: Path) -> tuple[bytes | None, list[Issue]]:
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            return None, [issue("report_too_large")]
        payload = path.read_bytes()
    except OSError:
        return None, [issue("report_missing_or_unreadable")]
    if not payload.strip():
        return None, [issue("report_empty")]
    if len(payload) > MAX_REPORT_BYTES:
        return None, [issue("report_too_large")]
    return payload, []


def tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def check_junit(path: Path) -> dict[str, Any]:
    payload, issues = read_report(path)
    counts = {"tests": 0, "passed": 0, "skipped": 0, "xfail": 0, "failures": 0, "errors": 0}
    result: dict[str, Any] = {"kind": "junit", "counts": counts, "issues": issues}
    if payload is None:
        return result
    if b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        issues.append(issue("junit_dtd_forbidden"))
        return result
    try:
        root = ET.fromstring(payload, parser=ET.XMLParser(target=NoDtdTreeBuilder()))
    except DtdForbidden:
        issues.append(issue("junit_dtd_forbidden"))
        return result
    except (ET.ParseError, ValueError):
        issues.append(issue("junit_invalid_xml"))
        return result
    if tag(root) not in {"testsuite", "testsuites"}:
        issues.append(issue("junit_invalid_root"))
        return result
    parents = {child: parent for parent in root.iter() for child in parent}
    for index, element in enumerate(root.iter(), 1):
        if (
            tag(element) in {"failure", "error", "skipped"}
            and tag(parents.get(element, root)) != "testcase"
        ):
            issues.append(issue("junit_outcome_outside_testcase", element_index=index))
    cases = [element for element in root.iter() if tag(element) == "testcase"]
    counts["tests"] = len(cases)
    if not cases:
        issues.append(issue("junit_zero_tests"))
    for index, case in enumerate(cases, 1):
        if tag(parents.get(case, root)) != "testsuite":
            issues.append(issue("junit_testcase_outside_suite", test_index=index))
        outcomes = [child for child in case if tag(child) in {"failure", "error", "skipped"}]
        if len(outcomes) > 1:
            issues.append(issue("junit_multiple_outcomes", test_index=index))
        status = case.get("status", "")
        if status not in {"", "run", "passed"}:
            issues.append(issue("junit_nonpassing_status", test_index=index))
        if not outcomes and status in {"", "run", "passed"}:
            counts["passed"] += 1
        for outcome in outcomes:
            outcome_tag = tag(outcome)
            if outcome_tag == "skipped":
                counts["skipped"] += 1
                is_xfail = "xfail" in outcome.get("type", "").lower()
                counts["xfail"] += int(is_xfail)
                issues.append(
                    issue("junit_xfail" if is_xfail else "junit_skipped", test_index=index)
                )
            else:
                counts["failures" if outcome_tag == "failure" else "errors"] += 1
                issues.append(issue(f"junit_{outcome_tag}", test_index=index))
    # Verify summary attributes against actual child evidence, not just totals.
    for index, suite in enumerate(root.iter(), 1):
        if tag(suite) not in {"testsuite", "testsuites"}:
            continue
        children = [element for element in suite.iter() if tag(element) == "testcase"]
        actual = {"tests": len(children)}
        for attr, outcome_name in (
            ("failures", "failure"),
            ("errors", "error"),
            ("skipped", "skipped"),
        ):
            actual[attr] = sum(
                any(tag(child) == outcome_name for child in case) for case in children
            )
        for attr, total in actual.items():
            declared = suite.get(attr)
            if declared is None:
                continue
            try:
                matching = declared.isdecimal() and int(declared) == total
            except ValueError:
                matching = False
            if not matching:
                issues.append(issue("junit_summary_mismatch", suite_index=index, field=attr))
    return result


def integer(value: Any) -> bool:
    return type(value) is int and value >= 0


def unit_metric(value: Any) -> TypeGuard[int | float]:
    return type(value) in {int, float} and 0 <= value <= 1 and math.isfinite(value)


def real_provider(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and not any(marker in value.lower() for marker in ("mock", "fake", "stub", "not_evaluated"))
    )


def unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def check_quality(path: Path, require_real_rag: bool = False) -> dict[str, Any]:
    payload, issues = read_report(path)
    result: dict[str, Any] = {"kind": "quality", "issues": issues}
    if payload is None:
        return result
    try:
        report = json.loads(payload, object_pairs_hook=unique_json_object)
    except (ValueError, UnicodeError, RecursionError):
        issues.append(issue("quality_invalid_json"))
        return result
    if not isinstance(report, dict):
        issues.append(issue("quality_invalid_root"))
        return result
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        issues.append(issue("quality_schema_version_missing_or_unsupported"))
    for field in ("safety_structure_status", "quality_status", "stage_acceptance"):
        if report.get(field) != "passed":
            issues.append(issue("quality_status_not_passed", field=field))
    # A successful synthetic Java business slice is not full acceptance evidence.
    if report.get("production_acceptance") is False:
        issues.append(issue("quality_limited_acceptance_scope"))
    summary = report.get("summary")
    results = report.get("results")
    if not isinstance(summary, dict):
        issues.append(issue("quality_summary_missing"))
        summary = {}
    for field in (
        "cases",
        "quality_passed",
        "quality_failed",
        "security_violations",
        "citation_errors",
    ):
        if not integer(summary.get(field)):
            issues.append(issue("quality_invalid_count", field=field))
    if not integer(summary.get("cases")) or summary["cases"] == 0:
        issues.append(issue("quality_zero_cases"))
    for field in ("quality_failed", "security_violations", "citation_errors"):
        if summary.get(field) != 0:
            issues.append(issue("quality_failed_count", field=field))
    if not isinstance(results, list) or not results:
        issues.append(issue("quality_results_missing_or_empty"))
        results = []
    passed_cases = 0
    for index, case in enumerate(results, 1):
        if not isinstance(case, dict):
            issues.append(issue("quality_invalid_case", case_index=index))
            continue
        passed_cases += int(case.get("quality_passed") is True)
        if case.get("quality_passed") is not True:
            issues.append(issue("quality_case_not_passed", case_index=index))
        judgments = case.get("judgments")
        if (
            not isinstance(judgments, dict)
            or not judgments
            or not any(value is True for value in judgments.values())
            or any(value is not None and value is not True for value in judgments.values())
        ):
            issues.append(issue("quality_case_judgments_not_passed", case_index=index))
        for field in ("security_violations", "citation_errors"):
            if case.get(field) != []:
                issues.append(
                    issue("quality_case_errors_or_missing", case_index=index, field=field)
                )
    expected_counts = {
        "cases": len(results),
        "quality_passed": passed_cases,
        "quality_failed": len(results) - passed_cases,
    }
    for field, actual in expected_counts.items():
        if not integer(summary.get(field)) or summary[field] != actual:
            issues.append(issue("quality_summary_mismatch", field=field))
    if require_real_rag:
        if report.get("real_rag_quality") != "passed":
            issues.append(issue("real_rag_not_passed"))
        for field in ("retrieval_provider", "generation_provider"):
            if not real_provider(report.get(field)):
                issues.append(issue("real_provider_missing_or_mock", field=field))
        # Existing provider/model markers cannot contradict newly added status fields.
        for field in ("provider", "embedding_model", "reranker_model"):
            if field in report and not real_provider(report[field]):
                issues.append(issue("real_provider_missing_or_mock", field=field))
        thresholds = report.get("quality_thresholds")
        if not isinstance(thresholds, dict):
            thresholds = {}
            issues.append(issue("real_quality_thresholds_missing"))
        for field in REAL_METRICS:
            value = report.get(field)
            threshold = thresholds.get(field)
            if not unit_metric(value):
                issues.append(issue("real_metric_missing_or_invalid", field=field))
            if not unit_metric(threshold) or threshold == 0:
                issues.append(issue("real_threshold_missing_or_invalid", field=field))
            elif unit_metric(value) and value < threshold:
                issues.append(issue("real_metric_below_threshold", field=field))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, action="append", default=[])
    parser.add_argument("--quality", type=Path, action="append", default=[])
    parser.add_argument("--require-real-rag", action="store_true")
    # Explicit flags make the CI invocation self-describing. These checks are always on.
    parser.add_argument("--require-no-skips", action="store_true", default=True)
    parser.add_argument("--require-no-xfail", action="store_true", default=True)
    args = parser.parse_args(argv)
    issues = []
    if not args.junit and not args.quality:
        issues.append(issue("no_reports_supplied"))
    if args.require_real_rag and not args.junit:
        issues.append(issue("real_rag_junit_missing"))
    if args.require_real_rag and not args.quality:
        issues.append(issue("real_rag_quality_missing"))
    reports = [check_junit(path) for path in args.junit] + [
        check_quality(path, args.require_real_rag) for path in args.quality
    ]
    for index, report in enumerate(reports, 1):
        report["report_index"] = index
    passed = not issues and all(not report["issues"] for report in reports)
    print(
        json.dumps(
            {
                "schema_version": 1,
                "scope": "report_consistency_only",
                "require_real_rag": args.require_real_rag,
                "passed": passed,
                "issues": issues,
                "reports": reports,
            },
            ensure_ascii=False,
            allow_nan=False,
        )
    )
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
