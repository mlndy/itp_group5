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


def test_run_preflight_combines_course_and_room_checks() -> None:
    """The combined preflight runner should include course and room issues."""
    issues = run_preflight_checks([make_course(class_size=-1)], [Room("R1", 0, "unknown")])

    entity_types = {issue["entity_type"] for issue in issues}
    assert {"course", "room"} <= entity_types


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
