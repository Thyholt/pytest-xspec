"""Selection keeps verification and strict-mode decisions tied to the full inventory."""

from typing import NamedTuple

import pytest

from tests.acceptance.scenarios import requirement_selection
from tests.acceptance.scenarios.requirements import multiple_requirements
from tests.acceptance.scenarios.selection import deselected_tests, missing_requirement
from tests.acceptance.types import ReadReport, UserProject


@pytest.mark.parametrize(
    "filters",
    [
        pytest.param(("-k", "selected"), id="keyword"),
        pytest.param(("-m", "chosen"), id="marker"),
    ],
)
def test_pytest_filters_keep_all_declared_requirements_in_coverage(
    user_project: UserProject, read_report: ReadReport, filters: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], deselected_tests)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    project.runpytest_subprocess(*filters, "--xspec-json=report.json")
    report = read_report(project)

    assert report["summary"] == {
        "requirements": 2,
        "passed": 1,
        "unverified": 1,
        "coverage": 50.0,
        "verified": False,
        "collection_errors": 0,
    }


@pytest.mark.parametrize(
    "filters",
    [
        pytest.param(("-k", "selected"), id="keyword"),
        pytest.param(("-m", "chosen"), id="marker"),
    ],
)
def test_strict_mode_fails_when_pytest_filters_exclude_required_tests(
    user_project: UserProject, filters: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], deselected_tests)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(*filters, "--xspec-strict")

    assert result.ret == pytest.ExitCode.TESTS_FAILED


@pytest.mark.parametrize(
    ("options", "expected_exit"),
    [
        pytest.param((), pytest.ExitCode.OK, id="execution"),
        pytest.param(("--collect-only",), pytest.ExitCode.TESTS_FAILED, id="discovery"),
    ],
)
@pytest.mark.parametrize(
    "selection",
    [
        pytest.param((), id="pytest-filters"),
        pytest.param(("--xspec-select=REQ-002", "--xspec-select=REQ-001"), id="requirements"),
    ],
)
def test_strict_mode_succeeds_for_passing_selected_tests_but_fails_for_collect_only(
    user_project: UserProject,
    options: tuple[str, ...],
    expected_exit: pytest.ExitCode,
    selection: tuple[str, ...],
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    result = project.runpytest_subprocess(
        *selection, "-k", "shared", "-m", "xspec", *options, "--xspec-strict"
    )

    assert result.ret == expected_exit


class VerificationCase(NamedTuple):
    options: tuple[str, ...]
    passed: int
    unverified: int
    coverage: float
    verified: bool


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            VerificationCase((), passed=2, unverified=0, coverage=100.0, verified=True),
            id="execution",
        ),
        pytest.param(
            VerificationCase(
                ("--collect-only",), passed=0, unverified=2, coverage=0.0, verified=False
            ),
            id="discovery",
        ),
    ],
)
@pytest.mark.parametrize(
    "selection",
    [
        pytest.param((), id="pytest-filters"),
        pytest.param(("--xspec-select=REQ-002", "--xspec-select=REQ-001"), id="requirements"),
    ],
)
def test_selected_tests_verify_requirements_when_they_pass_but_not_during_collect_only(
    user_project: UserProject,
    read_report: ReadReport,
    case: VerificationCase,
    selection: tuple[str, ...],
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess(
        *selection, "-k", "shared", "-m", "xspec", *case.options, "--xspec-json=report.json"
    )
    report = read_report(project)

    assert report["summary"] == {
        "requirements": 2,
        "passed": case.passed,
        "unverified": case.unverified,
        "coverage": case.coverage,
        "verified": case.verified,
        "collection_errors": 0,
    }


def test_passing_all_tests_verifies_all_declared_requirements(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess("--xspec-strict", "--xspec-json=report.json")
    report = read_report(project)

    assert result.ret == pytest.ExitCode.OK
    assert report["summary"] == {
        "requirements": 5,
        "passed": 5,
        "unverified": 0,
        "coverage": 100.0,
        "verified": True,
        "collection_errors": 0,
    }


@pytest.mark.parametrize(
    ("options", "expected_exit"),
    [
        pytest.param((), pytest.ExitCode.OK, id="execution"),
        pytest.param(("--collect-only",), pytest.ExitCode.OK, id="discovery"),
        pytest.param(("-k", "absent"), pytest.ExitCode.NO_TESTS_COLLECTED, id="no-matches"),
        pytest.param(("--xspec-strict",), pytest.ExitCode.TESTS_FAILED, id="strict-execution"),
        pytest.param(
            ("--xspec-strict", "--collect-only"),
            pytest.ExitCode.TESTS_FAILED,
            id="strict-discovery",
        ),
        pytest.param(
            ("--xspec-strict", "-k", "absent"), pytest.ExitCode.TESTS_FAILED, id="strict-no-matches"
        ),
    ],
)
def test_strict_mode_rejects_unverified_requirements_after_requirement_selection(
    user_project: UserProject, options: tuple[str, ...], expected_exit: pytest.ExitCode
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess("--xspec-select=REQ-001", *options)

    assert result.ret == expected_exit


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            VerificationCase((), passed=1, unverified=4, coverage=20.0, verified=False),
            id="execution",
        ),
        pytest.param(
            VerificationCase(
                ("--collect-only",), passed=0, unverified=5, coverage=0.0, verified=False
            ),
            id="discovery",
        ),
        pytest.param(
            VerificationCase(
                ("-k", "absent"), passed=0, unverified=5, coverage=0.0, verified=False
            ),
            id="no-matches",
        ),
    ],
)
@pytest.mark.parametrize(
    "strict_options",
    [pytest.param((), id="ordinary"), pytest.param(("--xspec-strict",), id="strict")],
)
def test_requirement_selection_keeps_all_declared_requirements_in_coverage(
    user_project: UserProject,
    read_report: ReadReport,
    case: VerificationCase,
    strict_options: tuple[str, ...],
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    project.runpytest_subprocess(
        "--xspec-select=REQ-001", *case.options, *strict_options, "--xspec-json=report.json"
    )
    report = read_report(project)

    assert report["summary"] == {
        "requirements": 5,
        "passed": case.passed,
        "unverified": case.unverified,
        "coverage": case.coverage,
        "verified": case.verified,
        "collection_errors": 0,
    }


@pytest.mark.parametrize(
    ("options", "expected_exit"),
    [
        pytest.param((), pytest.ExitCode.NO_TESTS_COLLECTED, id="ordinary"),
        pytest.param(("--xspec-strict",), pytest.ExitCode.TESTS_FAILED, id="strict"),
    ],
)
def test_selecting_a_requirement_without_tests_runs_no_tests(
    user_project: UserProject, options: tuple[str, ...], expected_exit: pytest.ExitCode
) -> None:
    project = user_project(["REQ-001"], missing_requirement)

    result = project.runpytest_subprocess("--xspec-select=REQ-001", *options)

    assert result.ret == expected_exit
    result.assert_outcomes(deselected=1)


def test_selecting_a_requirement_without_tests_leaves_it_unverified(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-001"], missing_requirement)

    project.runpytest_subprocess("--xspec-select=REQ-001", "--xspec-json=report.json")
    report = read_report(project)

    assert report["summary"] == {
        "requirements": 1,
        "passed": 0,
        "unverified": 1,
        "coverage": 0.0,
        "verified": False,
        "collection_errors": 0,
    }
