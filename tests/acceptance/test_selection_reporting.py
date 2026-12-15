"""JSON and terminal reports describe selection scope and requirement coverage."""

from types import ModuleType

import pytest

from tests.acceptance.scenarios import requirement_selection
from tests.acceptance.scenarios.reporting.selection_addopts import keyword as keyword_addopts
from tests.acceptance.scenarios.reporting.selection_addopts import marker as marker_addopts
from tests.acceptance.scenarios.requirements import multiple_requirements
from tests.acceptance.scenarios.selection import missing_requirement
from tests.acceptance.types import FileProject, ReadReport, UserProject


@pytest.mark.parametrize(
    "options",
    [
        pytest.param((), id="default-path"),
        pytest.param(("test_behavior.py",), id="file"),
        pytest.param((".",), id="directory"),
        pytest.param(("--collect-only",), id="discovery"),
        pytest.param(("test_behavior.py", "--collect-only"), id="file-discovery"),
    ],
)
def test_json_omits_scope_without_filters(
    user_project: UserProject, read_report: ReadReport, options: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess(*options, "--xspec-json=report.json")
    report = read_report(project)

    assert list(report) == ["requirements", "summary"]


@pytest.mark.parametrize(
    "options",
    [
        pytest.param((), id="default-path"),
        pytest.param(("test_behavior.py",), id="file"),
        pytest.param((".",), id="directory"),
        pytest.param(("--collect-only",), id="discovery"),
        pytest.param(("test_behavior.py", "--collect-only"), id="file-discovery"),
    ],
)
def test_terminal_omits_scope_without_filters(
    user_project: UserProject, options: tuple[str, ...]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    result = project.runpytest_subprocess(*options, "--xspec-report", "--color=no")

    assert result.ret == pytest.ExitCode.OK
    result.stdout.no_re_match_line(
        r"^(Selected requirements|Collection paths|Keyword filter|Marker filter|Discovery only):"
    )


def test_json_scope_shows_requirement_selection_without_pytest_filters(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess("--xspec-select=REQ-001", "--xspec-json=report.json")
    report = read_report(project)

    assert report.get("scope") == {
        "selected_requirements": ["REQ-001"],
        "collection_paths": ["."],
        "keyword_expression": "",
        "marker_expression": "",
        "collect_only": False,
    }


@pytest.mark.parametrize(
    ("filters", "keyword", "marker"),
    [
        pytest.param(("-k", "shared"), "shared", "", id="keyword"),
        pytest.param(("-m", "xspec"), "", "xspec", id="marker"),
        pytest.param(("-k", "shared", "-m", "xspec"), "shared", "xspec", id="both"),
    ],
)
def test_json_scope_shows_pytest_filters_without_requirement_selection(
    user_project: UserProject,
    read_report: ReadReport,
    filters: tuple[str, ...],
    keyword: str,
    marker: str,
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess(*filters, "--xspec-json=report.json")
    report = read_report(project)

    assert report.get("scope") == {
        "selected_requirements": [],
        "collection_paths": ["."],
        "keyword_expression": keyword,
        "marker_expression": marker,
        "collect_only": False,
    }


@pytest.mark.parametrize(
    ("selection", "selected_ids"),
    [
        pytest.param((), [], id="pytest-filters"),
        pytest.param(
            ("--xspec-select=REQ-002", "--xspec-select=REQ-001", "--xspec-select=REQ-002"),
            ["REQ-002", "REQ-001"],
            id="with-requirements",
        ),
    ],
)
@pytest.mark.parametrize(
    ("options", "collect_only"),
    [
        pytest.param((), False, id="execution"),
        pytest.param(("--collect-only",), True, id="discovery"),
    ],
)
def test_json_scope_shows_paths_filters_and_collect_only_without_duplicate_requirement_ids(
    user_project: UserProject,
    read_report: ReadReport,
    selection: tuple[str, ...],
    selected_ids: list[str],
    options: tuple[str, ...],
    collect_only: bool,
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    project.runpytest_subprocess(
        "test_behavior.py",
        *selection,
        "-k",
        "shared",
        "-m",
        "xspec",
        *options,
        "--xspec-json=report.json",
    )
    report = read_report(project)

    assert report.get("scope") == {
        "selected_requirements": selected_ids,
        "collection_paths": ["test_behavior.py"],
        "keyword_expression": "shared",
        "marker_expression": "xspec",
        "collect_only": collect_only,
    }


@pytest.mark.parametrize(
    ("filters", "scope_lines"),
    [
        pytest.param(
            ("-k", "shared"),
            (
                "Selected requirements: []",
                'Collection paths: ["test_behavior.py"]',
                "Keyword filter: shared",
                "Marker filter: (none)",
            ),
            id="keyword",
        ),
        pytest.param(
            ("-m", "xspec"),
            (
                "Selected requirements: []",
                'Collection paths: ["test_behavior.py"]',
                "Keyword filter: (none)",
                "Marker filter: xspec",
            ),
            id="marker",
        ),
        pytest.param(
            ("-k", "shared", "-m", "xspec"),
            (
                "Selected requirements: []",
                'Collection paths: ["test_behavior.py"]',
                "Keyword filter: shared",
                "Marker filter: xspec",
            ),
            id="both",
        ),
        pytest.param(
            (
                "--xspec-select=REQ-002",
                "--xspec-select=REQ-001",
                "--xspec-select=REQ-002",
                "-k",
                "shared",
                "-m",
                "xspec",
            ),
            (
                'Selected requirements: ["REQ-002", "REQ-001"]',
                'Collection paths: ["test_behavior.py"]',
                "Keyword filter: shared",
                "Marker filter: xspec",
            ),
            id="with-requirements",
        ),
    ],
)
@pytest.mark.parametrize(
    ("options", "discovery_line"),
    [
        pytest.param((), "Discovery only: no", id="execution"),
        pytest.param(("--collect-only",), "Discovery only: yes", id="discovery"),
    ],
)
def test_terminal_report_shows_selected_requirements_paths_filters_and_collect_only(
    user_project: UserProject,
    filters: tuple[str, ...],
    scope_lines: tuple[str, ...],
    options: tuple[str, ...],
    discovery_line: str,
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)
    expected_block = "\n".join((*scope_lines, discovery_line))

    result = project.runpytest_subprocess(
        "test_behavior.py", *filters, *options, "--xspec-report", "--color=no"
    )

    assert result.ret == pytest.ExitCode.OK
    assert expected_block + "\n" in result.stdout.str()


@pytest.mark.parametrize(
    ("scenario", "keyword_expression", "marker_expression"),
    [
        pytest.param(keyword_addopts, "shared", "", id="keyword"),
        pytest.param(marker_addopts, "", "xspec", id="marker"),
    ],
)
def test_json_scope_includes_filters_from_addopts(
    file_project: FileProject,
    read_report: ReadReport,
    scenario: ModuleType,
    keyword_expression: str,
    marker_expression: str,
) -> None:
    project = file_project(scenario)

    project.runpytest_subprocess("--xspec-json=report.json")
    report = read_report(project)

    assert report.get("scope") == {
        "selected_requirements": [],
        "collection_paths": ["."],
        "keyword_expression": keyword_expression,
        "marker_expression": marker_expression,
        "collect_only": False,
    }


@pytest.mark.parametrize(
    ("scenario", "filter_lines"),
    [
        pytest.param(
            keyword_addopts, ("Keyword filter: shared", "Marker filter: (none)"), id="keyword"
        ),
        pytest.param(
            marker_addopts, ("Keyword filter: (none)", "Marker filter: xspec"), id="marker"
        ),
    ],
)
def test_terminal_scope_includes_filters_from_addopts(
    file_project: FileProject, scenario: ModuleType, filter_lines: tuple[str, str]
) -> None:
    project = file_project(scenario)
    expected_block = "\n".join(
        (
            "Selected requirements: []",
            'Collection paths: ["."]',
            *filter_lines,
            "Discovery only: no",
        )
    )

    result = project.runpytest_subprocess("--xspec-report", "--color=no")

    assert result.ret == pytest.ExitCode.OK
    assert expected_block + "\n" in result.stdout.str()


def test_json_scope_uses_configured_testpaths_when_no_path_is_given(
    user_project: UserProject, read_report: ReadReport
) -> None:
    project = user_project(["REQ-003", "REQ-004"], requirement_selection)
    project.makefile(".ini", pytest="[pytest]\ntestpaths = test_inherited.py\n")

    result = project.runpytest_subprocess("--xspec-select=REQ-004", "--xspec-json=report.json")

    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=2, deselected=1)
    report = read_report(project)
    assert report.get("scope") == {
        "selected_requirements": ["REQ-004"],
        "collection_paths": ["test_inherited.py"],
        "keyword_expression": "",
        "marker_expression": "",
        "collect_only": False,
    }


@pytest.mark.parametrize(
    ("filters", "keyword", "marker"),
    [
        pytest.param(("-k", "absent"), "absent", "", id="keyword"),
        pytest.param(("-m", "not xspec"), "", "not xspec", id="marker"),
    ],
)
def test_json_scope_is_retained_when_no_tests_match(
    user_project: UserProject,
    read_report: ReadReport,
    filters: tuple[str, ...],
    keyword: str,
    marker: str,
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)

    result = project.runpytest_subprocess(*filters, "--xspec-json=report.json")
    report = read_report(project)

    assert result.ret == pytest.ExitCode.NO_TESTS_COLLECTED
    assert report.get("scope") == {
        "selected_requirements": [],
        "collection_paths": ["."],
        "keyword_expression": keyword,
        "marker_expression": marker,
        "collect_only": False,
    }


@pytest.mark.parametrize(
    ("filters", "filter_lines"),
    [
        pytest.param(
            ("-k", "absent"),
            ("Keyword filter: absent", "Marker filter: (none)"),
            id="keyword",
        ),
        pytest.param(
            ("-m", "not xspec"),
            ("Keyword filter: (none)", "Marker filter: not xspec"),
            id="marker",
        ),
    ],
)
def test_terminal_scope_is_retained_when_no_tests_match(
    user_project: UserProject, filters: tuple[str, ...], filter_lines: tuple[str, str]
) -> None:
    project = user_project(["REQ-001", "REQ-002"], multiple_requirements)
    expected_block = "\n".join(
        (
            "Selected requirements: []",
            'Collection paths: ["."]',
            *filter_lines,
            "Discovery only: no",
        )
    )

    result = project.runpytest_subprocess(*filters, "--xspec-report", "--color=no")

    assert result.ret == pytest.ExitCode.NO_TESTS_COLLECTED
    assert expected_block + "\n" in result.stdout.str()


@pytest.mark.parametrize(
    ("options", "coverage_line"),
    [
        pytest.param((), "Coverage: 20.0%", id="execution"),
        pytest.param(("--collect-only",), "Coverage: 0.0%", id="discovery"),
        pytest.param(("-k", "absent"), "Coverage: 0.0%", id="no-matches"),
    ],
)
@pytest.mark.parametrize("report_option", ["--xspec-report", "--xspec-strict"])
def test_terminal_coverage_includes_all_declared_requirements_after_selection(
    user_project: UserProject, options: tuple[str, ...], coverage_line: str, report_option: str
) -> None:
    project = user_project(
        ["REQ-001", "REQ-002", "REQ-003", "REQ-004", "Krav / æøå : 1, del"],
        requirement_selection,
    )
    project.makefile(".ini", pytest="[pytest]\nmarkers = chosen: selected test\n")

    result = project.runpytest_subprocess("--xspec-select=REQ-001", *options, report_option)

    result.stdout.fnmatch_lines(["Requirements: 5", coverage_line])


@pytest.mark.parametrize("report_option", ["--xspec-report", "--xspec-strict"])
def test_terminal_reports_selected_requirements_without_tests_as_missing(
    user_project: UserProject, report_option: str
) -> None:
    project = user_project(["REQ-001"], missing_requirement)

    result = project.runpytest_subprocess("--xspec-select=REQ-001", report_option)

    result.stdout.fnmatch_lines(["*REQ-001*MISSING*0*", "Unverified: 1", "Coverage: 0.0%"])
