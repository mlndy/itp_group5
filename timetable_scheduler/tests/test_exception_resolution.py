"""Tests for the exception-resolution queue and upload gate."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from data.models import Assignment, Course, Room, TimeSlot
from engine.guarded_generation import QuarantinedRequirement
from engine.remarks_interpreter import interpret_remarks
from output.exception_resolution import (
    build_resolution_queue,
    evaluate_upload_approval,
    export_exception_resolution_workbook,
)


def make_course(**overrides: object) -> Course:
    """Create a small Engineering course for approval tests."""
    values = {
        "module_code": "ENG1001",
        "activity": "Lecture",
        "prog_yr": "ENG/YR 1",
        "class_size": 30,
        "delivery_mode": "f2f",
        "teaching_weeks": [1],
        "week_pattern": "ALL",
        "staff_ids": ["S001"],
        "duration_hrs": 1,
        "group_ids": ["ENG/YR 1"],
        "source_file": "requirements.xlsx",
        "source_sheet": "Module",
        "source_row": 2,
    }
    values.update(overrides)
    course = Course(**values)
    course.remark_requirements = interpret_remarks(course.remarks)
    return course


def scheduled_assignment(**course_overrides: object) -> Assignment:
    """Return one valid scheduled assignment."""
    return Assignment(
        make_course(**course_overrides),
        Room("R1", 100, "physical"),
        TimeSlot("Monday", "09:00", 1),
    )


def complete_programme_rows() -> list[dict[str, object]]:
    """Return a minimal complete programme-year evidence row."""
    return [{"Programme/Year": "ENG/Y1", "Submission-Ready Status": "PASS", "Status": "COMPLETE"}]


def test_clean_submission_scope_passes_both_upload_gates() -> None:
    """A complete hard-safe run without exceptions should be upload-approved."""
    result = evaluate_upload_approval(
        [scheduled_assignment()],
        [],
        complete_programme_rows(),
        template2_ready=True,
        qualifying_programme_years=20,
        required_programme_years=20,
        submission_ready_programmes={"ENG/Y1"},
    )

    assert result.strict_status == "PASS"
    assert result.full_scope_status == "PASS"
    assert result.open_items == 0


def test_manual_remark_review_blocks_included_submission_scope() -> None:
    """An unclear remark for an included programme must block upload approval."""
    assignment = scheduled_assignment(remarks="Discuss with programme lead nearer to term")

    result = evaluate_upload_approval(
        [assignment],
        [],
        complete_programme_rows(),
        template2_ready=True,
        qualifying_programme_years=20,
        required_programme_years=20,
        submission_ready_programmes={"ENG/Y1"},
    )

    assert result.strict_status == "BLOCKED"
    assert result.full_scope_status == "BLOCKED"
    assert result.submission_scope_open_items == 1
    assert result.queue_rows[0]["Category"] == "Special request review"
    assert "Discuss with programme lead" in str(result.queue_rows[0]["Original Requirement or Reason"])


def test_quarantine_and_search_failure_remain_separate_resolution_items() -> None:
    """Source quarantines and scheduler failures require different corrective actions."""
    quarantine = QuarantinedRequirement(
        requirement_id="fixed.xlsx:Sheet1:4",
        source_file="fixed.xlsx",
        source_sheet="Sheet1",
        source_row=4,
        programme_year="ENG/YR 2",
        module_code="ENG2001",
        activity="Laboratory",
        teaching_weeks=(1, 2),
        disposition_reason="Missing fixed-session start time",
        issue_codes=("MISSING_START",),
        affected_occurrences=2,
    )
    unscheduled = Assignment(
        make_course(module_code="ENG3001", source_row=8),
        None,
        None,
        hard_violations=["Could not find feasible weekly room/day/start pattern"],
    )

    rows = build_resolution_queue([unscheduled], [quarantine])

    assert {row["Category"] for row in rows} == {"Input quarantine", "Scheduler search failure"}
    assert all(row["Resolution Status"] == "OPEN" for row in rows)
    assert all(row["Rerun Required"] == "Yes" for row in rows)
    search_row = next(row for row in rows if row["Category"] == "Scheduler search failure")
    assert search_row["Affected Assignment Rows"] == 1
    assert search_row["Affected Occurrences"] == ""


def test_upload_gate_uses_authoritative_search_failure_occurrence_count() -> None:
    """Shared or partial demand must use reconciled occurrence metrics, not row estimates."""
    unscheduled = Assignment(
        make_course(teaching_weeks=[1, 2, 3]),
        None,
        None,
        hard_violations=["Could not find feasible slot for week 1"],
    )

    result = evaluate_upload_approval(
        [unscheduled],
        [],
        [{"Programme/Year": "ENG/Y1", "Submission-Ready Status": "FAIL", "Status": "INCOMPLETE_UNSCHEDULED"}],
        template2_ready=False,
        qualifying_programme_years=0,
        required_programme_years=20,
        search_failure_occurrences=7,
    )

    assert result.search_failure_occurrences == 7
    search_check = next(row for row in result.check_rows if row["Check"] == "Scheduler search failures")
    assert search_check["Actual"] == 7


def test_scheduled_hard_violation_blocks_upload_even_without_queue_items() -> None:
    """The approval gate must never waive an invalid scheduled assignment."""
    assignment = scheduled_assignment()
    assignment.hard_violations = ["Room capacity exceeded"]

    result = evaluate_upload_approval(
        [assignment],
        [],
        complete_programme_rows(),
        template2_ready=True,
        qualifying_programme_years=20,
        required_programme_years=20,
        submission_ready_programmes={"ENG/Y1"},
    )

    assert result.strict_status == "BLOCKED"
    assert result.full_scope_status == "BLOCKED"
    hard_checks = [row for row in result.check_rows if row["Check"] == "Scheduled hard-constraint safety"]
    assert all(row["Status"] == "BLOCKED" for row in hard_checks)


def test_resolution_workbook_contains_controlled_queue_and_gate(tmp_path: Path) -> None:
    """The exported workbook should expose instructions, editable fields and approval checks."""
    assignment = scheduled_assignment(remarks="Special arrangement required")
    result = evaluate_upload_approval(
        [assignment],
        [],
        complete_programme_rows(),
        template2_ready=True,
        qualifying_programme_years=20,
        required_programme_years=20,
        submission_ready_programmes={"ENG/Y1"},
    )
    output = tmp_path / "exception_resolution.xlsx"

    export_exception_resolution_workbook(result, output, run_id="run-123")

    workbook = load_workbook(output)
    assert workbook.sheetnames == [
        "Overview",
        "Instructions",
        "Resolution Queue",
        "Repair Proposals",
        "Repair Application Audit",
        "Upload Approval",
    ]
    assert workbook["Overview"]["B2"].value == "run-123"
    queue = workbook["Resolution Queue"]
    headers = [cell.value for cell in queue[1]]
    assert "Resolution Status" in headers
    assert "Proposed Source Correction" in headers
    assert "Approved By" in headers
    assert "Verified Run ID" in headers
    assert len(queue.data_validations.dataValidation) == 2
    repairs = workbook["Repair Proposals"]
    repair_headers = [cell.value for cell in repairs[1]]
    assert "Decision" in repair_headers
    assert "Hard-Constraint Precheck" in repair_headers
    assert len(repairs.data_validations.dataValidation) == 1
    assert workbook["Upload Approval"]["C2"].value in {"PASS", "BLOCKED"}
