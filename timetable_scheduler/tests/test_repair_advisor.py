"""Tests for human-approved, hard-safe timetable repair proposals."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

from data.models import Assignment, Course, Room, TimeSlot
from engine.constraint_checker import count_hard_violations
from engine.remarks_interpreter import interpret_remarks
from engine.repair_advisor import (
    REPAIR_PROPOSAL_COLUMNS,
    apply_approved_repair_proposals,
    build_repair_proposals,
    repair_proposal_rows,
)


def make_course(**overrides: object) -> Course:
    """Return one small source-backed Engineering requirement."""
    values = {
        "module_code": "ENG1001",
        "activity": "Lecture",
        "prog_yr": "ENG/Y1",
        "class_size": 30,
        "delivery_mode": "f2f",
        "teaching_weeks": [1],
        "week_pattern": "ALL",
        "staff_ids": ["S001"],
        "duration_hrs": 1,
        "group_ids": ["ENG/Y1"],
        "source_file": "requirements.xlsx",
        "source_sheet": "Modules",
        "source_row": 2,
    }
    values.update(overrides)
    course = Course(**values)
    course.remark_requirements = interpret_remarks(course.remarks)
    return course


def repair_fixture() -> tuple[list[Assignment], list[Room], list[dict[str, object]]]:
    """Return a schedule where one movable class can free the required slot."""
    target = Assignment(
        make_course(
            module_code="ENG2001",
            staff_ids=["S002"],
            source_row=3,
            remarks="Monday 9am-10am",
        ),
        None,
        None,
        hard_violations=["Could not find feasible slot for week 1"],
        base_unscheduled_reason="Could not find feasible slot for week 1",
    )
    blocker = Assignment(
        make_course(module_code="ENG1001", source_row=2),
        Room("R1", 100, "physical"),
        TimeSlot("Monday", "09:00", 1),
    )
    programme_rows = [
        {
            "Programme/Year": "ENG/Y1",
            "Unscheduled Search Failures": 1,
            "Quarantined Occurrences": 0,
        }
    ]
    return [blocker, target], [Room("R1", 100, "physical")], programme_rows


def write_decisions(path: Path, rows: list[dict[str, object]], *, decision: str, approved_by: str) -> None:
    """Write a minimal controlled Repair Proposals sheet."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Repair Proposals"
    sheet.append(REPAIR_PROPOSAL_COLUMNS)
    for row in rows:
        row = dict(row)
        row["Decision"] = decision
        row["Approved By"] = approved_by
        row["Decision Date"] = "2026-07-18"
        sheet.append([row.get(column, "") for column in REPAIR_PROPOSAL_COLUMNS])
    workbook.save(path)


def test_repair_proposal_moves_only_non_fixed_assignment(monkeypatch) -> None:
    """A proposal may move a flexible blocker and must remain hard-safe."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])
    assignments, rooms, programme_rows = repair_fixture()

    proposals = build_repair_proposals(assignments, rooms, programme_rows)

    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.displaced is assignments[0]
    assert proposal.displaced.is_fixed is False
    assert proposal.proposed_target.timeslot == TimeSlot("Monday", "09:00", 1)
    assert proposal.replacement is not None
    assert proposal.replacement.timeslot == TimeSlot("Monday", "10:00", 1)
    assert proposal.expected_completion is True
    assert count_hard_violations([proposal.proposed_target, proposal.replacement]) == 0


def test_fixed_assignment_is_never_proposed_for_displacement(monkeypatch) -> None:
    """Authoritative fixed sessions must remain immovable in repair search."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])
    assignments, rooms, programme_rows = repair_fixture()
    assignments[0].is_fixed = True

    proposals = build_repair_proposals(assignments, rooms, programme_rows)

    assert proposals == []


def test_only_explicitly_accepted_proposal_is_applied(monkeypatch, tmp_path: Path) -> None:
    """Pending proposals must not change a schedule; accepted proposals require an approver."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])
    assignments, rooms, programme_rows = repair_fixture()
    proposals = build_repair_proposals(assignments, rooms, programme_rows)
    rows = repair_proposal_rows(proposals, "run-1")
    pending = tmp_path / "pending.xlsx"
    write_decisions(pending, rows, decision="PENDING", approved_by="Scheduler A")

    unchanged, pending_results = apply_approved_repair_proposals(assignments, rooms, pending)

    assert unchanged == assignments
    assert pending_results == []

    accepted = tmp_path / "accepted.xlsx"
    write_decisions(accepted, rows, decision="ACCEPTED", approved_by="Scheduler A")
    repaired, results = apply_approved_repair_proposals(assignments, rooms, accepted)

    assert [result.status for result in results] == ["APPLIED"]
    assert sum(1 for item in repaired if item.timeslot is not None) == 2
    assert {item.timeslot.start_time for item in repaired if item.timeslot is not None} == {"09:00", "10:00"}
    assert count_hard_violations(repaired) == 0


def test_accepted_proposal_without_approver_is_rejected(monkeypatch, tmp_path: Path) -> None:
    """A decision without accountable approval must never alter the timetable."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])
    assignments, rooms, programme_rows = repair_fixture()
    rows = repair_proposal_rows(build_repair_proposals(assignments, rooms, programme_rows), "run-1")
    workbook = tmp_path / "unapproved.xlsx"
    write_decisions(workbook, rows, decision="ACCEPTED", approved_by="")

    repaired, results = apply_approved_repair_proposals(assignments, rooms, workbook)

    assert repaired == assignments
    assert [result.status for result in results] == ["REJECTED"]
    assert "no approver" in results[0].reason.casefold()


def test_tampered_accepted_proposal_is_rejected(monkeypatch, tmp_path: Path) -> None:
    """Staff may approve or reject a proposal but cannot alter its placement details."""
    from generator import scheduler

    monkeypatch.setattr(scheduler, "VALID_DAYS", ["Monday"])
    monkeypatch.setattr(scheduler, "VALID_START_TIMES", ["09:00", "10:00"])
    assignments, rooms, programme_rows = repair_fixture()
    rows = repair_proposal_rows(build_repair_proposals(assignments, rooms, programme_rows), "run-1")
    rows[0]["Replacement Start"] = "09:00"
    workbook = tmp_path / "unsafe.xlsx"
    write_decisions(workbook, rows, decision="ACCEPTED", approved_by="Scheduler A")

    repaired, results = apply_approved_repair_proposals(assignments, rooms, workbook)

    assert repaired == assignments
    assert [result.status for result in results] == ["REJECTED"]
    assert "details changed" in results[0].reason.casefold()
