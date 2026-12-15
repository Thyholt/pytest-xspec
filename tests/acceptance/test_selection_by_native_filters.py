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
    "selection",
    [
        pytest.param(("-k", "selected"), id="keyword"),
        pytest.param(("-m", "chosen"), id="marker"),
    ],
)
def test_pytest_filters_run_matching_tests_and_exclude_the_rest(
    user_project: UserProject, selection: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], deselected_tests)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(*selection)

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=1, deselected=2)


@pytest.mark.parametrize(
    "selection",
    [
        pytest.param(("-k", "selected"), id="keyword"),
        pytest.param(("-m", "chosen"), id="marker"),
    ],
)
def test_pytest_filters_keep_excluded_tests_in_the_requirement_report(
    user_project: UserProject, read_report: ReadReport, selection: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], deselected_tests)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    project.runpytest_subprocess("--xspec-json=report.json", *selection)
    report = read_report(project)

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
