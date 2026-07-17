"""Tests for input preflight validation."""

from __future__ import annotations

from data.loader import CommonModuleRule
from data.models import Course, Room
from engine.preflight_validator import partition_preflight_courses, run_preflight_checks, validate_courses, validate_rooms


def make_course(**overrides: object) -> Course:
    """Create a small test course."""
    data = {
        "module_code": "ENG1001",
        "activity": "Lecture",
        "prog_yr": "ENG/YR 1",
        "class_size": 30,
        "delivery_mode": "f2f",
        "teaching_weeks": [1],
        "week_pattern": "ALL",
        "staff_ids": ["S001"],
        "duration_hrs": 2,
        "is_common_module": False,
    }
    data.update(overrides)
    return Course(**data)


def test_preflight_detects_invalid_course_size() -> None:
    """Class sizes must be positive."""
    issues = validate_courses([make_course(class_size=0)], [Room("R1", 100, "physical")])

    assert any(issue["issue"] == "Class size is not positive" for issue in issues)


def test_preflight_detects_missing_suitable_room() -> None:
    """Face-to-face courses need a physical room with enough capacity."""
    issues = validate_courses([make_course(class_size=120)], [Room("R1", 80, "physical")])

    assert any("no physical room with enough capacity" in issue["issue"] for issue in issues)


def test_preflight_detects_invalid_room_capacity() -> None:
    """Room capacities must be positive."""
    issues = validate_rooms([Room("R1", 0, "physical")])

    assert any(issue["issue"] == "Room capacity is not positive" for issue in issues)


def test_preflight_quarantines_missing_programme_year() -> None:
    """Demand without a student identity must not enter scheduling."""
    course = make_course(prog_yr="", source_file="input.xlsx", source_sheet="Module", source_row=4)

    valid, quarantined, _issues = partition_preflight_courses(
        [course],
        [Room("R1", 100, "physical")],
        [],
    )

    assert valid == []
    assert quarantined[0].issue_codes == ("MISSING_PROGRAMME_YEAR",)


def test_preflight_quarantines_missing_tutor_identity() -> None:
    """Demand without a tutor ID or name cannot be clash-checked safely."""
    course = make_course(staff_ids=[], staff_names=[])

    valid, quarantined, _issues = partition_preflight_courses(
        [course],
        [Room("R1", 100, "physical")],
        [],
    )

    assert valid == []
    assert quarantined[0].issue_codes == ("MISSING_STAFF_IDENTITY",)


def test_preflight_detects_duplicate_room_ids_conservatively() -> None:
    """Case and whitespace variants cannot represent separate room resources."""
    issues = validate_rooms([Room("R1", 50, "physical"), Room(" r1 ", 50, "physical")])

    assert any(issue["issue_code"] == "DUPLICATE_ROOM_ID" for issue in issues)


def test_preflight_reports_noncanonical_programme_year_format() -> None:
    """Compact programme/year labels should be reported before scheduling."""
    issues = validate_courses(
        [make_course(prog_yr="EPE/1")],
        [Room("R1", 100, "physical")],
    )

    issue = next(issue for issue in issues if issue["issue_code"] == "PROGRAMME_YEAR_FORMAT_NORMALISED")
    assert "EPE/Y1" in issue["issue"]
    assert issue["disposition"] == "warning"


def test_preflight_reports_noncanonical_group_label() -> None:
    """Group aliases are reported without changing the source value."""
    issues = validate_courses(
        [make_course(prog_yr="EPE/Y1", group_ids=["EPE Y1 - 80 pax/P1 - EPE"])],
        [Room("R1", 100, "physical")],
    )

    issue = next(issue for issue in issues if issue["issue_code"] == "GROUP_ID_FORMAT_NORMALISED")
    assert "EPE/Y1/P1 - EPE" in issue["issue"]
    assert issue["disposition"] == "warning"


def test_preflight_reports_group_programme_year_mismatch() -> None:
    """A group from another programme/year must be reviewed before scheduling."""
    issues = validate_courses(
        [make_course(prog_yr="EPE/Y1", group_ids=["SBE/Y1"])],
        [Room("R1", 100, "physical")],
    )

    issue = next(issue for issue in issues if issue["issue_code"] == "GROUP_ID_PROGRAMME_YEAR_MISMATCH")
    assert issue["disposition"] == "quarantine"


def test_preflight_reports_and_expands_unambiguous_all_year_group() -> None:
    """All-year shorthand is accepted only when programme evidence is clear."""
    issues = validate_courses(
        [make_course(module_code="DSC3002A", prog_yr="YR1/2/3", group_ids=["YR1/2/3"])],
        [Room("R1", 300, "physical")],
    )

    assert any(issue["issue_code"] == "ALL_YEARS_GROUP_EXPANDED" for issue in issues)
    assert not any(issue["issue_code"] == "AMBIGUOUS_GROUP_IDENTITY" for issue in issues)


def test_preflight_expands_explicit_shared_programme_label() -> None:
    """Explicit multi-programme labels should reserve every listed cohort."""
    issues = validate_courses(
        [
            make_course(
                module_code="ENG1103",
                prog_yr="EEE and ISE CBE/Yr 1",
                group_ids=["EEE and ISE CBE/Yr 1"],
            )
        ],
        [Room("R1", 200, "physical")],
    )

    assert any(issue["issue_code"] == "SHARED_GROUP_EXPANDED" for issue in issues)
    assert not any(issue["issue_code"] == "AMBIGUOUS_GROUP_IDENTITY" for issue in issues)


def test_run_preflight_combines_course_and_room_checks() -> None:
    """The combined preflight runner should include course and room issues."""
    issues = run_preflight_checks([make_course(class_size=-1)], [Room("R1", 0, "unknown")])

    entity_types = {issue["entity_type"] for issue in issues}
    assert {"course", "room"} <= entity_types


def test_preflight_flags_possible_staff_spelling_variant_without_merging() -> None:
    """Near-identical tutor names should be reviewed rather than assumed equal."""
    issues = run_preflight_checks(
        [
            make_course(module_code="ENG1001", staff_ids=["Tan Rui Zhen"]),
            make_course(module_code="ENG1002", staff_ids=["Tan Rui Zen"]),
        ],
        [Room("R1", 100, "physical")],
    )

    issue = next(issue for issue in issues if issue["issue_code"] == "POSSIBLE_STAFF_IDENTITY_VARIANT")
    assert "has not merged" in issue["recommendation"]
    assert issue["disposition"] == "warning"


def test_invalid_course_is_quarantined_before_scheduling() -> None:
    """Malformed course rows should be excluded while valid rows continue."""
    valid_course = make_course(module_code="ENG2001")
    invalid_course = make_course(module_code="ENG2002", class_size=0, source_file="input.xlsx", source_sheet="Module", source_row=8)

    valid, quarantined, issues = partition_preflight_courses(
        [valid_course, invalid_course],
        [Room("R1", 100, "physical")],
        [],
    )

    assert valid == [valid_course]
    assert len(quarantined) == 1
    assert quarantined[0].requirement_id == "input.xlsx:Module:8"
    assert quarantined[0].issue_codes == ("INVALID_CLASS_SIZE",)
    assert any(issue["disposition"] == "quarantine" for issue in issues)


def test_room_shortage_is_reported_without_quarantining_valid_demand() -> None:
    """A valid large class should remain demand even when no room can fit it."""
    course = make_course(class_size=200)

    valid, quarantined, issues = partition_preflight_courses(
        [course],
        [Room("R1", 100, "physical")],
        [],
    )

    assert valid == [course]
    assert quarantined == []
    assert any(issue["disposition"] == "resource" for issue in issues)


def test_multi_code_common_module_requires_authoritative_output_mapping() -> None:
    """Different module codes must not be silently collapsed into one output code."""
    rule = CommonModuleRule(
        "shared-aliases",
        ("ASE1011", "ESE1101", "SBE1101"),
        1,
        ("ASE", "ESE", "SBE"),
        (),
        False,
    )
    course = make_course(module_code="ASE1011", prog_yr="ASE/YR 1", is_common_module=True)

    valid, quarantined, issues = partition_preflight_courses(
        [course],
        [Room("R1", 100, "physical")],
        [rule],
    )

    assert valid == []
    assert quarantined[0].issue_codes == ("COMMON_MULTI_CODE_MAPPING_REQUIRED",)
    assert any("multiple module codes" in issue["issue"] for issue in issues)
