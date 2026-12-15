"""Select and discover exact requirement associations within pytest's collection scope."""

import re

import pytest

from tests.acceptance.expectations import expected
from tests.acceptance.scenarios import requirement_selection
from tests.acceptance.scenarios.cli import collection_error
from tests.acceptance.scenarios.requirements import invalid_deselected_marker, multiple_requirements
from tests.acceptance.scenarios.selection import missing_requirement
from tests.acceptance.types import ReadReport, UserProject


def test_selecting_one_requirement_excludes_unrelated_and_unmarked_tests(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(
        "--xspec-select=REQ-001", "--xspec-json=report.json", "-s"
    )

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=2, deselected=6)
    assert [
        line.partition("FIXTURE EXECUTED: ")[2]
        for line in result.stdout.lines
        if "FIXTURE EXECUTED: " in line
    ] == [
        "test_behavior.py::test_first_behavior",
        "test_behavior.py::test_shared_behavior",
    ]
    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status="PASSED",
        tests=[
            ("test_behavior.py::test_first_behavior", "PASSED"),
            ("test_behavior.py::test_shared_behavior", "PASSED"),
        ],
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status="DESELECTED",
        tests=[
            ("test_behavior.py::test_shared_behavior", "PASSED"),
            ("test_behavior.py::test_second_behavior", "DESELECTED"),
        ],
    )


def test_selection_treats_unicode_spaces_and_a_comma_as_one_exact_id(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del", "Krav / æøå : 1"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(
        "--xspec-select=Krav / æøå : 1, del", "--xspec-json=report.json", "--strict-markers"
    )

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=1, deselected=7)
    report = read_report(project)
    assert expected(report["requirements"]["Krav / æøå : 1, del"]).to_have(
        status="PASSED", tests=[("test_behavior.py::test_opaque_behavior", "PASSED")]
    )
    assert expected(report["requirements"]["Krav / æøå : 1"]).to_have(status="MISSING", tests=[])


@pytest.mark.parametrize(
    "selection",
    [
        ("--xspec-select=REQ-001", "--xspec-select=REQ-002", "--xspec-select=REQ-001"),
        ("--xspec-select=REQ-002", "--xspec-select=REQ-001", "--xspec-select=REQ-002"),
    ],
    ids=["first-then-second", "second-then-first"],
)
def test_repeated_selections_and_overlapping_markers_run_each_test_once(
    user_project: UserProject, read_report: ReadReport, selection: tuple[str, ...]
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(*selection, "--xspec-json=report.json", "-s")

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=3, deselected=5)
    assert [
        line.partition("FIXTURE EXECUTED: ")[2]
        for line in result.stdout.lines
        if "FIXTURE EXECUTED: " in line
    ] == [
        "test_behavior.py::test_first_behavior",
        "test_behavior.py::test_shared_behavior",
        "test_behavior.py::test_second_behavior",
    ]
    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status="PASSED",
        tests=[
            ("test_behavior.py::test_first_behavior", "PASSED"),
            ("test_behavior.py::test_shared_behavior", "PASSED"),
        ],
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status="PASSED",
        tests=[
            ("test_behavior.py::test_shared_behavior", "PASSED"),
            ("test_behavior.py::test_second_behavior", "PASSED"),
        ],
    )


@pytest.mark.parametrize(
    ("filters", "executed", "first_outcome", "shared_outcome"),
    [
        (("-k", "shared"), "test_shared_behavior", "DESELECTED", "PASSED"),
        (("-m", "chosen"), "test_first_behavior", "PASSED", "DESELECTED"),
        (
            ("-k", "first or second", "-m", "chosen"),
            "test_first_behavior",
            "PASSED",
            "DESELECTED",
        ),
    ],
    ids=["keyword", "marker", "both"],
)
def test_requirement_selection_intersects_with_native_filters_within_collected_paths(
    user_project: UserProject,
    read_report: ReadReport,
    filters: tuple[str, ...],
    executed: str,
    first_outcome: str,
    shared_outcome: str,
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(
        "test_behavior.py", "--xspec-select=REQ-001", *filters, "--xspec-json=report.json", "-s"
    )

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=1, deselected=4)
    assert [
        line.partition("FIXTURE EXECUTED: ")[2]
        for line in result.stdout.lines
        if "FIXTURE EXECUTED: " in line
    ] == [f"test_behavior.py::{executed}"]
    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status="DESELECTED",
        tests=[
            ("test_behavior.py::test_first_behavior", first_outcome),
            ("test_behavior.py::test_shared_behavior", shared_outcome),
        ],
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status="DESELECTED",
        tests=[
            ("test_behavior.py::test_shared_behavior", shared_outcome),
            ("test_behavior.py::test_second_behavior", "DESELECTED"),
        ],
    )
    assert expected(report["requirements"]["REQ-003"]).to_have(status="MISSING", tests=[])
    assert expected(report["requirements"]["REQ-004"]).to_have(status="MISSING", tests=[])


@pytest.mark.parametrize(
    ("options", "outcome"),
    [
        pytest.param((), "PASSED", id="execution"),
        pytest.param(("--collect-only",), "SKIPPED", id="discovery"),
    ],
)
@pytest.mark.parametrize(
    "selection",
    [
        pytest.param((), id="pytest-filters"),
        pytest.param(("--xspec-select=REQ-002", "--xspec-select=REQ-001"), id="requirements"),
    ],
)
def test_a_selected_shared_test_is_reported_under_every_associated_requirement(
    user_project: UserProject,
    read_report: ReadReport,
    options: tuple[str, ...],
    outcome: str,
    selection: tuple[str, ...],
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess(
        *selection, "-k", "shared", "-m", "xspec", *options, "--xspec-json=report.json"
    )
    report = read_report(project)

    assert expected(report["requirements"]["REQ-001"]).to_have(
        status=outcome, tests=[("test_behavior.py::test_shared_behavior", outcome)]
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status=outcome, tests=[("test_behavior.py::test_shared_behavior", outcome)]
    )


@pytest.mark.parametrize(
    "expected_tests",
    [
        pytest.param(
            [
                ("test_behavior.py::test_second_behavior", "DESELECTED"),
                ("test_behavior.py::test_shared_behavior", "PASSED"),
            ],
            id="excluded-first",
        ),
        pytest.param(
            [
                ("test_behavior.py::test_shared_behavior", "PASSED"),
                ("test_behavior.py::test_second_behavior", "DESELECTED"),
            ],
            id="shared-first",
        ),
    ],
)
def test_a_passing_shared_test_does_not_verify_a_requirement_with_excluded_tests(
    user_project: UserProject, read_report: ReadReport, expected_tests: list[tuple[str, str]]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], requirement_selection)
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")
    result = project.runpytest_subprocess(
        *(nodeid for nodeid, _ in expected_tests),
        "--xspec-select=REQ-001",
        "--xspec-strict",
        "--xspec-json=report.json",
    )

    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(passed=1, deselected=1)
    report = read_report(project)
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status="PASSED", tests=[("test_behavior.py::test_shared_behavior", "PASSED")]
    )
    assert expected(report["requirements"]["REQ-002"]).to_have(
        status="DESELECTED", tests=expected_tests
    )


@pytest.mark.parametrize(
    ("options", "outcome"),
    [
        pytest.param((), "PASSED", id="execution"),
        pytest.param(("--collect-only",), "SKIPPED", id="discovery"),
        pytest.param(("-k", "absent"), "DESELECTED", id="no-matches"),
    ],
)
def test_requirement_selection_keeps_all_declared_requirements_and_selected_test_results(
    user_project: UserProject, read_report: ReadReport, options: tuple[str, ...], outcome: str
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    project.runpytest_subprocess("--xspec-select=REQ-001", *options, "--xspec-json=report.json")
    report = read_report(project)

    assert list(report["requirements"]) == [
        "REQ-001",
        "REQ-002",
        "REQ-003",
        "REQ-004",
        "Krav / æøå : 1, del",
    ]
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status=outcome,
        tests=[
            ("test_behavior.py::test_first_behavior", outcome),
            ("test_behavior.py::test_shared_behavior", outcome),
        ],
    )


def test_selecting_a_requirement_without_tests_reports_it_as_missing(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-001"], missing_requirement)

    project.runpytest_subprocess("--xspec-select=REQ-001", "--xspec-json=report.json")
    report = read_report(project)

    assert expected(report["requirements"]["REQ-001"]).to_have(status="MISSING", tests=[])


@pytest.mark.parametrize(
    ("requirement", "options", "outcome", "module_status", "module_outcome"),
    [
        pytest.param("REQ-003", (), "PASSED", "PASSED", "PASSED", id="module-execution"),
        pytest.param("REQ-004", (), "PASSED", "DESELECTED", "DESELECTED", id="class-execution"),
        pytest.param(
            "REQ-003", ("--collect-only",), "SKIPPED", "SKIPPED", "SKIPPED", id="module-discovery"
        ),
        pytest.param(
            "REQ-004", ("--collect-only",), "SKIPPED", "SKIPPED", "DESELECTED", id="class-discovery"
        ),
    ],
)
def test_module_and_class_requirements_report_each_parameterized_test_case(
    user_project: UserProject,
    read_report: ReadReport,
    requirement: str,
    options: tuple[str, ...],
    outcome: str,
    module_status: str,
    module_outcome: str,
) -> None:
    project = user_project(["REQ-003", "REQ-004"], requirement_selection)
    expected_tests = [
        ("test_inherited.py::TestBehavior::test_parameterized_behavior[first]", outcome),
        ("test_inherited.py::TestBehavior::test_parameterized_behavior[second]", outcome),
    ]

    project.runpytest_subprocess(
        "test_inherited.py", f"--xspec-select={requirement}", *options, "--xspec-json=report.json"
    )
    report = read_report(project)

    assert expected(report["requirements"]["REQ-004"]).to_have(status=outcome, tests=expected_tests)
    assert expected(report["requirements"]["REQ-003"]).to_have(
        status=module_status,
        tests=[("test_inherited.py::test_module_behavior", module_outcome), *expected_tests],
    )


@pytest.mark.parametrize(
    ("requirement", "selected_ids"),
    [
        pytest.param(
            "REQ-003",
            [
                "test_inherited.py::test_module_behavior",
                "test_inherited.py::TestBehavior::test_parameterized_behavior[first]",
                "test_inherited.py::TestBehavior::test_parameterized_behavior[second]",
            ],
            id="module",
        ),
        pytest.param(
            "REQ-004",
            [
                "test_inherited.py::TestBehavior::test_parameterized_behavior[first]",
                "test_inherited.py::TestBehavior::test_parameterized_behavior[second]",
            ],
            id="class",
        ),
    ],
)
def test_collect_only_lists_the_tests_selected_by_module_and_class_requirements(
    user_project: UserProject, requirement: str, selected_ids: list[str]
) -> None:
    project = user_project(["REQ-003", "REQ-004"], requirement_selection)

    discovered = project.runpytest_subprocess(
        "test_inherited.py", f"--xspec-select={requirement}", "--collect-only", "-q", "-s"
    )
    executed = project.runpytest_subprocess(
        "test_inherited.py", f"--xspec-select={requirement}", "-s"
    )
    discovered_ids = re.findall(r"^test_inherited\.py::.+$", discovered.stdout.str(), re.MULTILINE)
    executed_ids = re.findall(r"TEST BODY EXECUTED: (.+)", executed.stdout.str())

    assert discovered.ret == executed.ret == pytest.ExitCode.OK
    assert "TEST BODY EXECUTED:" not in discovered.stdout.str()
    assert discovered_ids == selected_ids
    assert executed_ids == selected_ids


@pytest.mark.parametrize(
    ("event", "executed_ids"),
    [
        pytest.param(
            "FIXTURE EXECUTED",
            [
                "test_behavior.py::test_first_behavior",
                "test_behavior.py::test_shared_behavior",
                "test_behavior.py::test_second_behavior",
                "test_behavior.py::test_unmarked_behavior",
                "test_behavior.py::test_opaque_behavior",
            ],
            id="fixtures",
        ),
        pytest.param(
            "TEST BODY EXECUTED",
            [
                "test_behavior.py::test_first_behavior",
                "test_behavior.py::test_shared_behavior",
                "test_behavior.py::test_second_behavior",
                "test_behavior.py::test_unmarked_behavior",
                "test_behavior.py::test_opaque_behavior",
                "test_inherited.py::test_module_behavior",
                "test_inherited.py::TestBehavior::test_parameterized_behavior[first]",
                "test_inherited.py::TestBehavior::test_parameterized_behavior[second]",
            ],
            id="test-bodies",
        ),
    ],
)
def test_collect_only_without_filters_does_not_run_fixtures_or_tests(
    user_project: UserProject, event: str, executed_ids: list[str]
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    discovered = project.runpytest_subprocess("--collect-only", "-q", "-s")
    executed = project.runpytest_subprocess("-s")
    discovered_ids = re.findall(f"{event}: (.+)", discovered.stdout.str())
    observed_ids = re.findall(f"{event}: (.+)", executed.stdout.str())

    assert discovered.ret == executed.ret == pytest.ExitCode.OK
    executed.assert_outcomes(passed=8)
    assert discovered_ids == []
    assert observed_ids == executed_ids


def test_discovery_lists_the_execution_selection_without_running_fixtures_or_bodies(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    discovered = project.runpytest_subprocess(
        "--xspec-select=REQ-001", "--collect-only", "-q", "--xspec-json=report.json", "-s"
    )
    discovery_report = read_report(project)
    executed = project.runpytest_subprocess(
        "--xspec-select=REQ-001", "--xspec-json=report.json", "-s"
    )
    execution_report = read_report(project)

    assert discovered.ret == executed.ret == pytest.ExitCode.OK
    assert "FIXTURE EXECUTED:" not in discovered.stdout.str()
    assert "TEST BODY EXECUTED:" not in discovered.stdout.str()
    assert [line for line in discovered.stdout.lines if line.startswith("test_behavior.py::")] == [
        "test_behavior.py::test_first_behavior",
        "test_behavior.py::test_shared_behavior",
    ]
    assert expected(discovery_report["requirements"]["REQ-001"]).to_have(
        status="SKIPPED",
        tests=[
            ("test_behavior.py::test_first_behavior", "SKIPPED"),
            ("test_behavior.py::test_shared_behavior", "SKIPPED"),
        ],
    )
    assert expected(execution_report["requirements"]["REQ-001"]).to_have(
        status="PASSED",
        tests=[
            ("test_behavior.py::test_first_behavior", "PASSED"),
            ("test_behavior.py::test_shared_behavior", "PASSED"),
        ],
    )
    assert [
        line.partition("FIXTURE EXECUTED: ")[2]
        for line in executed.stdout.lines
        if "FIXTURE EXECUTED: " in line
    ] == [
        "test_behavior.py::test_first_behavior",
        "test_behavior.py::test_shared_behavior",
    ]
    assert [
        line.partition("TEST BODY EXECUTED: ")[2]
        for line in executed.stdout.lines
        if "TEST BODY EXECUTED: " in line
    ] == [
        "test_behavior.py::test_first_behavior",
        "test_behavior.py::test_shared_behavior",
    ]


@pytest.mark.parametrize("selection", [("UNKNOWN",), ("REQ-001", "UNKNOWN"), ("REQ-00",)])
@pytest.mark.parametrize(
    "options",
    [pytest.param((), id="execution"), pytest.param(("--collect-only",), id="discovery")],
)
def test_selecting_an_unknown_requirement_id_reports_a_usage_error_before_tests_run(
    user_project: UserProject, selection: tuple[str, ...], options: tuple[str, ...]
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess(
        *(f"--xspec-select={identifier}" for identifier in selection), "-s", *options
    )

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    message = result.stdout.str() + result.stderr.str()
    assert "unrecognized arguments" not in message.lower()
    assert "unknown" in message.lower()
    assert selection[-1] in message
    assert "FIXTURE EXECUTED:" not in result.stdout.str()
    assert "TEST BODY EXECUTED:" not in result.stdout.str()


def test_invalid_collected_markers_are_rejected_even_if_selection_excludes_the_test(
    user_project: UserProject,
) -> None:
    project = user_project(["REQ-001"], invalid_deselected_marker)

    result = project.runpytest_subprocess("--xspec-select=REQ-001", "-k", "selected")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    message = result.stdout.str() + result.stderr.str()
    assert "unrecognized arguments" not in message.lower()
    assert "UNKNOWN" in message
    assert "test_behavior.py::test_invalid" in message


@pytest.mark.parametrize(
    ("options", "outcome"),
    [
        pytest.param((), "PASSED", id="execution"),
        pytest.param(("--collect-only",), "SKIPPED", id="discovery"),
    ],
)
def test_requirement_selection_does_not_hide_test_collection_errors(
    user_project: UserProject, read_report: ReadReport, options: tuple[str, ...], outcome: str
) -> None:
    project = user_project(["REQ-001"], collection_error)

    result = project.runpytest_subprocess(
        "--xspec-select=REQ-001",
        "--continue-on-collection-errors",
        "--xspec-strict",
        "--xspec-json=report.json",
        *options,
    )

    assert result.ret == pytest.ExitCode.TESTS_FAILED
    report = read_report(project)
    assert report["summary"]["collection_errors"] == 1
    assert report["summary"]["verified"] is False
    assert expected(report["requirements"]["REQ-001"]).to_have(
        status=outcome,
        tests=[("test_behavior.py::test_behavior", outcome)],
    )
