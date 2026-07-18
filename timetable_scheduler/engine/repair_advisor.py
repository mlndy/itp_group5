"""Generate and apply human-approved, hard-safe timetable repair proposals."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook

from config import ENABLE_REMARK_INTERPRETATION
from data.models import Assignment, Course, Room, TimeSlot
from engine.constraint_checker import (
    check_hard_constraints,
    course_groups,
    course_staff_keys,
)
from engine.programme_year import canonical_programme_year_from_source
from generator.scheduler import (
    _is_unscheduled,
    _target_retry_weeks,
    build_schedule_index,
    get_candidate_room_groups,
    schedule_course_for_weeks,
)


REPAIR_DECISIONS = ("PENDING", "ACCEPTED", "REJECTED")
REPAIR_PROPOSAL_COLUMNS = [
    "Proposal ID",
    "Source Run ID",
    "Priority",
    "Programme/Year",
    "Completion Gap Before",
    "Expected Programme-Year Completion",
    "Target Module",
    "Target Activity",
    "Target Source Workbook",
    "Target Source Sheet",
    "Target Source Row",
    "Teaching Week",
    "Original Unscheduled Reason",
    "Proposed Target Day",
    "Proposed Target Start",
    "Proposed Target Room1",
    "Proposed Target Room2",
    "Target Delivery Mode",
    "Displaced Module",
    "Displaced Activity",
    "Displaced Programme/Year",
    "Displaced Source Workbook",
    "Displaced Source Sheet",
    "Displaced Source Row",
    "Original Day",
    "Original Start",
    "Original Room1",
    "Original Room2",
    "Replacement Day",
    "Replacement Start",
    "Replacement Room1",
    "Replacement Room2",
    "Replacement Delivery Mode",
    "Expected Scheduled Occurrence Gain",
    "Fixed Sessions Moved",
    "Hard-Constraint Precheck",
    "Decision",
    "Approved By",
    "Decision Date",
    "Decision Notes",
]

REPAIR_APPLICATION_COLUMNS = [
    "Proposal ID",
    "Decision",
    "Approved By",
    "Decision Date",
    "Application Status",
    "Application Reason",
]


@dataclass(frozen=True, slots=True)
class RepairProposal:
    """One deterministic repair that adds demand without moving fixed sessions."""

    proposal_id: str
    priority: int
    programme_year: str
    completion_gap_before: int
    expected_completion: bool
    target: Assignment
    target_week: int
    proposed_target: Assignment
    displaced: Assignment | None
    replacement: Assignment | None
    original_reason: str


@dataclass(frozen=True, slots=True)
class RepairApplicationResult:
    """Audit result for one explicitly accepted repair proposal."""

    proposal_id: str
    decision: str
    approved_by: str
    decision_date: str
    status: str
    reason: str


def _course_key(course: Course) -> tuple[str, str, str, str, str, str]:
    """Return a stable source-backed course identity."""
    return (
        str(course.source_file or "").casefold(),
        str(course.source_sheet or "").casefold(),
        str(course.source_row or ""),
        str(course.module_code or "").casefold(),
        str(course.activity or "").casefold(),
        str(course.prog_yr or "").casefold(),
    )


def _programme_year(course: Course) -> str:
    """Return the canonical programme-year for a course when unambiguous."""
    return canonical_programme_year_from_source(course.prog_yr, course.source_file)


def _is_fixed(assignment: Assignment) -> bool:
    """Return True for every authoritative fixed-session marker."""
    return bool(
        assignment.is_fixed
        or assignment.fixed_source
        or assignment.course.is_fixed_requirement
        or assignment.course.fixed_source
    )


def _programme_gaps(programme_rows: list[dict[str, object]]) -> dict[str, int]:
    """Return scheduler-only completion gaps by canonical programme-year."""
    gaps: dict[str, int] = {}
    for row in programme_rows:
        programme = canonical_programme_year_from_source(
            row.get("Canonical programme-year") or row.get("Programme/Year"),
        )
        quarantined = int(row.get("Quarantined occurrences") or row.get("Quarantined Occurrences") or 0)
        search_failures = int(row.get("Search failures") or row.get("Unscheduled Search Failures") or 0)
        if programme and quarantined == 0 and search_failures > 0:
            gaps[programme] = search_failures
    return gaps


def _groups_overlap(left: Course, right: Course) -> bool:
    """Return True when exact, parent, or subgroup identities overlap."""
    left_groups = course_groups(left)
    right_groups = course_groups(right)
    return bool(left_groups & right_groups) or any(
        left_group.startswith(f"{right_group}/") or right_group.startswith(f"{left_group}/")
        for left_group in left_groups
        for right_group in right_groups
    )


def _room_ids(assignment: Assignment | None) -> tuple[str, ...]:
    """Return all assigned room IDs in output order."""
    if assignment is None:
        return ()
    return tuple(room.room_id for room in assignment.all_rooms)


def _candidate_room_ids(
    assignment: Assignment,
    rooms: list[Room],
    enable_remark_interpretation: bool,
) -> set[str]:
    """Return room IDs that can participate in a target placement."""
    return {
        room.room_id.casefold()
        for group in get_candidate_room_groups(
            assignment.course,
            rooms,
            enable_remark_interpretation=enable_remark_interpretation,
        )
        for room in group
    }


def _blocker_priority(
    target: Assignment,
    blocker: Assignment,
    candidate_room_ids: set[str],
) -> tuple[object, ...]:
    """Rank likely blockers deterministically before bounded repair search."""
    shares_people = bool(course_staff_keys(target.course) & course_staff_keys(blocker.course)) or _groups_overlap(
        target.course,
        blocker.course,
    )
    same_programme = _programme_year(target.course) == _programme_year(blocker.course)
    uses_candidate_room = any(room_id.casefold() in candidate_room_ids for room_id in _room_ids(blocker))
    slot = blocker.timeslot
    return (
        0 if shares_people else 1,
        0 if same_programme else 1,
        0 if uses_candidate_room else 1,
        blocker.course.module_code.casefold(),
        blocker.course.activity.casefold(),
        slot.day if slot else "",
        slot.start_time if slot else "",
        _course_key(blocker.course),
    )


def _place_one_week(
    course: Course,
    week: int,
    rooms: list[Room],
    existing: list[Assignment],
    *,
    max_candidate_patterns: int,
    enable_remark_interpretation: bool,
) -> Assignment | None:
    """Return one hard-safe weekly placement, or None when none is found."""
    placed = schedule_course_for_weeks(
        course,
        [week],
        rooms,
        existing,
        build_schedule_index(existing),
        max_candidate_patterns=max_candidate_patterns,
        enable_remark_interpretation=enable_remark_interpretation,
    )
    scheduled = [item for item in placed if not _is_unscheduled(item) and not item.hard_violations]
    return scheduled[0] if len(scheduled) == 1 else None


def _hard_safe(
    assignments: Iterable[Assignment],
    enable_remark_interpretation: bool,
) -> tuple[bool, str]:
    """Validate every scheduled assignment, anchoring fixed sessions first."""
    scheduled = [item for item in assignments if not _is_unscheduled(item)]
    ordered = sorted(
        scheduled,
        key=lambda item: (
            0 if _is_fixed(item) else 1,
            item.timeslot.week if item.timeslot else 0,
            item.timeslot.day if item.timeslot else "",
            item.timeslot.start_time if item.timeslot else "",
            _course_key(item.course),
        ),
    )
    checked: list[Assignment] = []
    for assignment in ordered:
        violations = check_hard_constraints(
            assignment,
            checked,
            enable_remark_interpretation=enable_remark_interpretation,
        )
        if violations:
            return False, " | ".join(violations)
        checked.append(assignment)
    return True, "PASS"


def _proposal_id(
    target: Assignment,
    target_week: int,
    proposed_target: Assignment,
    displaced: Assignment | None,
    replacement: Assignment | None,
) -> str:
    """Return a stable identifier for one concrete repair plan."""
    payload = repr(
        (
            _course_key(target.course),
            target_week,
            proposed_target.timeslot,
            _room_ids(proposed_target),
            proposed_target.selected_delivery_mode,
            _course_key(displaced.course) if displaced else (),
            displaced.timeslot if displaced else None,
            _room_ids(displaced),
            replacement.timeslot if replacement else None,
            _room_ids(replacement),
            replacement.selected_delivery_mode if replacement else "",
        )
    )
    return f"RP-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12].upper()}"


def _make_proposal(
    target: Assignment,
    target_week: int,
    proposed_target: Assignment,
    displaced: Assignment | None,
    replacement: Assignment | None,
    completion_gap: int,
    priority: int,
) -> RepairProposal:
    """Create one immutable proposal from validated placements."""
    return RepairProposal(
        proposal_id=_proposal_id(target, target_week, proposed_target, displaced, replacement),
        priority=priority,
        programme_year=_programme_year(target.course),
        completion_gap_before=completion_gap,
        expected_completion=completion_gap == 1,
        target=target,
        target_week=target_week,
        proposed_target=proposed_target,
        displaced=displaced,
        replacement=replacement,
        original_reason=" | ".join(target.hard_violations) or "Unscheduled without recorded reason",
    )


def build_repair_proposals(
    assignments: list[Assignment],
    rooms: list[Room],
    programme_rows: list[dict[str, object]],
    *,
    max_proposals: int = 20,
    max_blockers_per_assignment: int = 80,
    max_candidate_patterns: int = 300,
    enable_remark_interpretation: bool = ENABLE_REMARK_INTERPRETATION,
) -> list[RepairProposal]:
    """Build bounded one-occurrence repairs for near-complete programme-years."""
    gaps = _programme_gaps(programme_rows)
    if not gaps or max_proposals <= 0:
        return []
    scheduled = [item for item in assignments if not _is_unscheduled(item) and not item.hard_violations]
    candidates: list[tuple[int, str, Assignment, int]] = []
    for assignment in assignments:
        if not _is_unscheduled(assignment):
            continue
        programme = _programme_year(assignment.course)
        weeks = _target_retry_weeks(assignment, enable_remark_interpretation)
        if programme not in gaps or len(weeks) != 1 or _is_fixed(assignment):
            continue
        candidates.append((gaps[programme], programme, assignment, weeks[0]))
    candidates.sort(key=lambda item: (item[0], item[1], _course_key(item[2].course), item[3]))

    proposals: list[RepairProposal] = []
    for completion_gap, _programme, target, week in candidates:
        direct = _place_one_week(
            target.course,
            week,
            rooms,
            scheduled,
            max_candidate_patterns=max_candidate_patterns,
            enable_remark_interpretation=enable_remark_interpretation,
        )
        if direct is not None:
            safe, _reason = _hard_safe([*scheduled, direct], enable_remark_interpretation)
            if safe:
                proposals.append(
                    _make_proposal(target, week, direct, None, None, completion_gap, len(proposals) + 1)
                )
                if len(proposals) >= max_proposals:
                    break
                continue

        candidate_room_ids = _candidate_room_ids(target, rooms, enable_remark_interpretation)
        blockers = [
            item
            for item in scheduled
            if not _is_fixed(item) and item.timeslot is not None and item.timeslot.week == week
        ]
        blockers.sort(key=lambda item: _blocker_priority(target, item, candidate_room_ids))
        for blocker in blockers[:max_blockers_per_assignment]:
            remaining = [item for item in scheduled if item is not blocker]
            proposed_target = _place_one_week(
                target.course,
                week,
                rooms,
                remaining,
                max_candidate_patterns=max_candidate_patterns,
                enable_remark_interpretation=enable_remark_interpretation,
            )
            if proposed_target is None:
                continue
            replacement = _place_one_week(
                blocker.course,
                week,
                rooms,
                [*remaining, proposed_target],
                max_candidate_patterns=max_candidate_patterns,
                enable_remark_interpretation=enable_remark_interpretation,
            )
            if replacement is None:
                continue
            safe, _reason = _hard_safe(
                [*remaining, proposed_target, replacement],
                enable_remark_interpretation,
            )
            if not safe:
                continue
            proposals.append(
                _make_proposal(
                    target,
                    week,
                    proposed_target,
                    blocker,
                    replacement,
                    completion_gap,
                    len(proposals) + 1,
                )
            )
            break
        if len(proposals) >= max_proposals:
            break
    return proposals


def _assignment_fields(prefix: str, assignment: Assignment | None) -> dict[str, object]:
    """Return workbook fields for one proposed or displaced assignment."""
    rooms = _room_ids(assignment)
    slot = assignment.timeslot if assignment else None
    return {
        f"{prefix} Day": slot.day if slot else "",
        f"{prefix} Start": slot.start_time if slot else "",
        f"{prefix} Room1": rooms[0] if rooms else "",
        f"{prefix} Room2": rooms[1] if len(rooms) > 1 else "",
    }


def repair_proposal_rows(proposals: list[RepairProposal], run_id: str) -> list[dict[str, object]]:
    """Return editable workbook rows for deterministic repair proposals."""
    rows: list[dict[str, object]] = []
    for proposal in proposals:
        displaced = proposal.displaced
        row: dict[str, object] = {
            "Proposal ID": proposal.proposal_id,
            "Source Run ID": run_id,
            "Priority": proposal.priority,
            "Programme/Year": proposal.programme_year,
            "Completion Gap Before": proposal.completion_gap_before,
            "Expected Programme-Year Completion": "Yes" if proposal.expected_completion else "No",
            "Target Module": proposal.target.course.module_code,
            "Target Activity": proposal.target.course.activity,
            "Target Source Workbook": proposal.target.course.source_file,
            "Target Source Sheet": proposal.target.course.source_sheet,
            "Target Source Row": proposal.target.course.source_row or "",
            "Teaching Week": proposal.target_week,
            "Original Unscheduled Reason": proposal.original_reason,
            "Target Delivery Mode": proposal.proposed_target.selected_delivery_mode,
            "Displaced Module": displaced.course.module_code if displaced else "",
            "Displaced Activity": displaced.course.activity if displaced else "",
            "Displaced Programme/Year": _programme_year(displaced.course) if displaced else "",
            "Displaced Source Workbook": displaced.course.source_file if displaced else "",
            "Displaced Source Sheet": displaced.course.source_sheet if displaced else "",
            "Displaced Source Row": displaced.course.source_row or "" if displaced else "",
            "Replacement Delivery Mode": proposal.replacement.selected_delivery_mode if proposal.replacement else "",
            "Expected Scheduled Occurrence Gain": 1,
            "Fixed Sessions Moved": "No",
            "Hard-Constraint Precheck": "PASS",
            "Decision": "PENDING",
            "Approved By": "",
            "Decision Date": "",
            "Decision Notes": "",
        }
        row.update(_assignment_fields("Proposed Target", proposal.proposed_target))
        row.update(_assignment_fields("Original", displaced))
        row.update(_assignment_fields("Replacement", proposal.replacement))
        rows.append(row)
    return rows


def repair_application_rows(results: list[RepairApplicationResult]) -> list[dict[str, object]]:
    """Return workbook rows for approved-proposal application evidence."""
    return [
        {
            "Proposal ID": result.proposal_id,
            "Decision": result.decision,
            "Approved By": result.approved_by,
            "Decision Date": result.decision_date,
            "Application Status": result.status,
            "Application Reason": result.reason,
        }
        for result in results
    ]


def _normalised_row_value(value: object) -> str:
    """Return a stable text value from an imported workbook cell."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value or "").strip()


def load_accepted_repair_rows(path: Path) -> list[dict[str, object]]:
    """Load explicitly accepted repair rows from a prior resolution workbook."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Repair Proposals" not in workbook.sheetnames:
            raise ValueError("Approved repair workbook has no Repair Proposals sheet")
        sheet = workbook["Repair Proposals"]
        headers = [str(cell.value or "").strip() for cell in sheet[1]]
        required = {"Proposal ID", "Decision", "Approved By"}
        if not required <= set(headers):
            raise ValueError("Approved repair workbook is missing required decision columns")
        rows: list[dict[str, object]] = []
        for values in sheet.iter_rows(min_row=2, values_only=True):
            row = {header: value for header, value in zip(headers, values)}
            if _normalised_row_value(row.get("Decision")).upper() == "ACCEPTED":
                rows.append(row)
        return rows
    finally:
        workbook.close()


def _row_course_key(row: dict[str, object], prefix: str) -> tuple[str, str, str, str, str]:
    """Return a course key encoded in a repair workbook row."""
    return (
        _normalised_row_value(row.get(f"{prefix} Source Workbook")).casefold(),
        _normalised_row_value(row.get(f"{prefix} Source Sheet")).casefold(),
        _normalised_row_value(row.get(f"{prefix} Source Row")),
        _normalised_row_value(row.get(f"{prefix} Module")).casefold(),
        _normalised_row_value(row.get(f"{prefix} Activity")).casefold(),
    )


def _find_target(
    assignments: list[Assignment],
    row: dict[str, object],
    enable_remark_interpretation: bool,
) -> Assignment | None:
    """Find the unscheduled placeholder represented by an accepted proposal."""
    target_key = _row_course_key(row, "Target")
    week = int(row.get("Teaching Week") or 0)
    for assignment in assignments:
        if not _is_unscheduled(assignment) or _is_fixed(assignment) or _course_key(assignment.course)[:5] != target_key:
            continue
        if week in _target_retry_weeks(assignment, enable_remark_interpretation):
            return assignment
    return None


def _find_displaced(assignments: list[Assignment], row: dict[str, object]) -> Assignment | None:
    """Find the exact scheduled non-fixed assignment a proposal expects to move."""
    if not _normalised_row_value(row.get("Displaced Module")):
        return None
    displaced_key = _row_course_key(row, "Displaced")
    week = int(row.get("Teaching Week") or 0)
    for assignment in assignments:
        if _is_unscheduled(assignment) or _is_fixed(assignment) or _course_key(assignment.course)[:5] != displaced_key:
            continue
        slot = assignment.timeslot
        rooms = _room_ids(assignment)
        if (
            slot
            and slot.week == week
            and slot.day == _normalised_row_value(row.get("Original Day"))
            and slot.start_time == _normalised_row_value(row.get("Original Start"))
            and (rooms[0] if rooms else "") == _normalised_row_value(row.get("Original Room1"))
            and (rooms[1] if len(rooms) > 1 else "") == _normalised_row_value(row.get("Original Room2"))
        ):
            return assignment
    return None


def _rooms_from_row(row: dict[str, object], prefix: str, rooms: list[Room]) -> tuple[Room, ...]:
    """Resolve one or two proposed room IDs against the current room inventory."""
    room_lookup = {room.room_id.casefold(): room for room in rooms}
    room_ids = [
        _normalised_row_value(row.get(f"{prefix} Room1")),
        _normalised_row_value(row.get(f"{prefix} Room2")),
    ]
    resolved: list[Room] = []
    for room_id in room_ids:
        if not room_id:
            continue
        room = room_lookup.get(room_id.casefold())
        if room is None:
            raise ValueError(f"Room no longer exists: {room_id}")
        resolved.append(room)
    if not resolved:
        raise ValueError("Proposal does not provide a room")
    return tuple(resolved)


def _assignment_from_row(
    course: Course,
    row: dict[str, object],
    prefix: str,
    delivery_column: str,
    rooms: list[Room],
) -> Assignment:
    """Create a proposed assignment from a controlled workbook row."""
    assigned_rooms = _rooms_from_row(row, prefix, rooms)
    return Assignment(
        course=course,
        room=assigned_rooms[0],
        timeslot=TimeSlot(
            _normalised_row_value(row.get(f"{prefix} Day")),
            _normalised_row_value(row.get(f"{prefix} Start")),
            int(row.get("Teaching Week") or 0),
        ),
        additional_rooms=tuple(assigned_rooms[1:]),
        selected_delivery_mode=_normalised_row_value(row.get(delivery_column)),
    )


def apply_approved_repair_proposals(
    assignments: list[Assignment],
    rooms: list[Room],
    workbook_path: Path | None,
    *,
    enable_remark_interpretation: bool = ENABLE_REMARK_INTERPRETATION,
) -> tuple[list[Assignment], list[RepairApplicationResult]]:
    """Apply accepted proposals only after stale-state and full hard checks pass."""
    if workbook_path is None:
        return list(assignments), []
    accepted_rows = load_accepted_repair_rows(Path(workbook_path))
    current = list(assignments)
    results: list[RepairApplicationResult] = []
    for row in accepted_rows:
        proposal_id = _normalised_row_value(row.get("Proposal ID"))
        approved_by = _normalised_row_value(row.get("Approved By"))
        decision_date = _normalised_row_value(row.get("Decision Date"))
        if not approved_by:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    "Accepted proposal has no approver.",
                )
            )
            continue
        target = _find_target(current, row, enable_remark_interpretation)
        if target is None:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    "Target unscheduled requirement no longer matches the current run.",
                )
            )
            continue
        expects_displacement = bool(_normalised_row_value(row.get("Displaced Module")))
        displaced = _find_displaced(current, row) if expects_displacement else None
        if expects_displacement and displaced is None:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    "Expected non-fixed assignment no longer matches the current run.",
                )
            )
            continue
        try:
            proposed_target = _assignment_from_row(
                target.course,
                row,
                "Proposed Target",
                "Target Delivery Mode",
                rooms,
            )
            replacement = (
                _assignment_from_row(
                    displaced.course,
                    row,
                    "Replacement",
                    "Replacement Delivery Mode",
                    rooms,
                )
                if displaced is not None
                else None
            )
        except (TypeError, ValueError) as exc:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    str(exc),
                )
            )
            continue
        expected_id = _proposal_id(
            target,
            int(row.get("Teaching Week") or 0),
            proposed_target,
            displaced,
            replacement,
        )
        if proposal_id != expected_id:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    "Proposal placement details changed after generation.",
                )
            )
            continue
        tentative = [item for item in current if item is not target and item is not displaced]
        tentative.append(proposed_target)
        if replacement is not None:
            tentative.append(replacement)
        safe, reason = _hard_safe(tentative, enable_remark_interpretation)
        if not safe:
            results.append(
                RepairApplicationResult(
                    proposal_id,
                    "ACCEPTED",
                    approved_by,
                    decision_date,
                    "REJECTED",
                    f"Hard-constraint revalidation failed: {reason}",
                )
            )
            continue
        current = tentative
        results.append(
            RepairApplicationResult(
                proposal_id,
                "ACCEPTED",
                approved_by,
                decision_date,
                "APPLIED",
                "Applied on rerun after exact-state and hard-constraint validation.",
            )
        )
    return current, results
