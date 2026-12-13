"""Selection preserves known test identities; uncollected tests cannot be identified."""

import pytest

from tests.acceptance.expectations import expected
from tests.acceptance.scenarios.selection import (
    deselected_tests,
    missing_requirement,
    outside_collected_path,
)
from tests.acceptance.types import ReadReport, UserProject


@pytest.mark.parametrize(
    ("selection", "keyword", "marker"),
    [(("-k", "selected"), "selected", ""), (("-m", "chosen"), "", "chosen")],
    ids=["keyword", "marker"],
)
def test_selection_keeps_deselected_requirement_tests_in_the_report(
    user_project: UserProject,
    read_report: ReadReport,
    selection: tuple[str, str],
    keyword: str,
    marker: str,
) -> None:
    project = user_project(["REQ-001", "REQ-002"], deselected_tests)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess("--xspec-strict", "--xspec-json=report.json", *selection)

    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(passed=1, deselected=2)
    assert f"Keyword filter: {keyword or '(none)'}" in result.stdout.lines
    assert f"Marker filter: {marker or '(none)'}" in result.stdout.lines
    report = read_report(project)
    assert report.get("scope") == {
        "selected_requirements": [],
        "collection_paths": ["."],
        "keyword_expression": keyword,
        "marker_expression": marker,
        "collect_only": False,
    }
    assert report["summary"]["coverage"] == 50.0
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status="PASSED", tests=[("test_behavior.py::test_selected", "PASSED")]
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status="DESELECTED",
        tests=[("test_excluded.py::test_other", "DESELECTED")],
    )


def test_a_requirement_without_any_collected_test_is_missing(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-001"], missing_requirement)

    project.runpytest_subprocess("--xspec-json=report.json")

    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(status="MISSING", tests=[])


def test_a_test_outside_the_collected_path_is_not_reported_as_deselected(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-001"], outside_collected_path)

    project.runpytest_subprocess("test_behavior.py", "--xspec-json=report.json")

    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(status="MISSING", tests=[])
