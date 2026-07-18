"""Export a controlled exception-resolution queue and upload-approval gate."""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from data.models import Assignment
from engine.programme_year import canonical_programme_year, programme_year_report_value_from_source
from engine.repair_advisor import (
    REPAIR_APPLICATION_COLUMNS,
    REPAIR_DECISIONS,
    REPAIR_PROPOSAL_COLUMNS,
    RepairApplicationResult,
    RepairProposal,
    repair_application_rows,
    repair_proposal_rows,
)
from engine.remarks_interpreter import course_remark_requirements


RESOLUTION_STATUSES = (
    "OPEN",
    "SOURCE_CORRECTED",
    "REQUEST_CLARIFIED",
    "APPROVED_NON_HARD_EXCEPTION",
    "NOT_APPLICABLE",
)
VERIFICATION_RESULTS = ("PENDING_RERUN", "PASS", "FAIL")

QUEUE_COLUMNS = [
    "Issue ID",
    "Category",
    "Severity",
    "Programme/Year",
    "Module",
    "Activity",
    "Teaching Weeks",
    "Affected Assignment Rows",
    "Affected Occurrences",
    "Source Workbook",
    "Source Sheet",
    "Source Row",
    "Original Requirement or Reason",
    "System Classification",
    "Recommended Action",
    "Submission Scope",
    "Resolution Status",
    "Proposed Source Correction",
    "Decision or Approval Notes",
    "Owner",
    "Approved By",
    "Decision Date",
    "Rerun Required",
    "Verified Run ID",
    "Verification Result",
]


@dataclass(frozen=True, slots=True)
class UploadApprovalResult:
    """Calculated upload-approval status for one pipeline run."""

    strict_status: str
    full_scope_status: str
    open_items: int
    submission_scope_open_items: int
    search_failure_occurrences: int
    queue_rows: tuple[dict[str, object], ...]
    check_rows: tuple[dict[str, object], ...]
    repair_proposals: tuple[RepairProposal, ...] = ()
    repair_application_results: tuple[RepairApplicationResult, ...] = ()


def _issue_id(*parts: object) -> str:
    """Return a stable short identifier for one resolution item."""
    payload = "|".join(str(part or "").strip().casefold() for part in parts)
    return f"EX-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12].upper()}"


def _weeks_text(values: object) -> str:
    """Return teaching weeks as compact comma-separated text."""
    if isinstance(values, (list, tuple, set)):
        return ", ".join(str(value) for value in values)
    return str(values or "")


def _submission_scope(programme_year: object, source_file: object, ready_programmes: set[str]) -> str:
    """Return whether an issue belongs to the strict saved submission scope."""
    reported = programme_year_report_value_from_source(programme_year, source_file)
    canonical = canonical_programme_year(reported)
    return "Yes" if canonical and canonical in ready_programmes else "No"


def _recommended_search_action(reasons: list[str]) -> tuple[str, str]:
    """Classify an unscheduled result and return a safe operational action."""
    text = " ".join(reasons).casefold()
    if "candidate pattern" in text or "search limit" in text:
        return "Search limitation", "Rerun with an approved higher search limit, then verify the new run."
    if "room" in text or "capacity" in text:
        return "Room feasibility", "Review suitable room supply, capacity, type and approved delivery arrangement."
    if "tutor" in text or "student group" in text or "cohort" in text:
        return "Tutor or cohort conflict", "Confirm availability with the programme lead and correct the source requirement."
    if "calendar" in text or "blocked" in text or "holiday" in text:
        return "Calendar restriction", "Verify calendar evidence or obtain an approved alternative timeslot."
    if "explicit" in text or "remark" in text or "request" in text:
        return "Special-request infeasibility", "Clarify the request and update the authoritative source before rerunning."
    return "Unresolved feasibility", "Verify the source requirement and review feasible room, time, tutor and cohort options."


def _base_queue_row(
    *,
    issue_id: str,
    category: str,
    severity: str,
    programme_year: object,
    module: object,
    activity: object,
    weeks: object,
    affected_assignment_rows: int,
    affected_occurrences: object,
    source_file: object,
    source_sheet: object,
    source_row: object,
    reason: object,
    classification: str,
    action: str,
    submission_scope: str,
) -> dict[str, object]:
    """Return one queue row with blank controlled-resolution fields."""
    return {
        "Issue ID": issue_id,
        "Category": category,
        "Severity": severity,
        "Programme/Year": programme_year or "",
        "Module": module or "",
        "Activity": activity or "",
        "Teaching Weeks": _weeks_text(weeks),
        "Affected Assignment Rows": affected_assignment_rows,
        "Affected Occurrences": affected_occurrences,
        "Source Workbook": source_file or "",
        "Source Sheet": source_sheet or "",
        "Source Row": source_row or "",
        "Original Requirement or Reason": reason or "",
        "System Classification": classification,
        "Recommended Action": action,
        "Submission Scope": submission_scope,
        "Resolution Status": "OPEN",
        "Proposed Source Correction": "",
        "Decision or Approval Notes": "",
        "Owner": "",
        "Approved By": "",
        "Decision Date": "",
        "Rerun Required": "Yes",
        "Verified Run ID": "",
        "Verification Result": "PENDING_RERUN",
    }


def build_resolution_queue(
    assignments: list[Assignment],
    quarantined_requirements: list[object],
    submission_ready_programmes: set[str] | None = None,
) -> list[dict[str, object]]:
    """Build one traceable queue for quarantines, search failures and unclear remarks."""
    ready_programmes = submission_ready_programmes or set()
    rows: list[dict[str, object]] = []

    for item in quarantined_requirements:
        source_file = getattr(item, "source_file", "")
        source_sheet = getattr(item, "source_sheet", "")
        source_row = getattr(item, "source_row", "")
        programme = getattr(item, "programme_year", "")
        module = getattr(item, "module_code", "")
        activity = getattr(item, "activity", "")
        reason = getattr(item, "disposition_reason", "Input requirement was quarantined.")
        rows.append(
            _base_queue_row(
                issue_id=_issue_id("quarantine", source_file, source_sheet, source_row, module, activity),
                category="Input quarantine",
                severity="BLOCKING",
                programme_year=programme,
                module=module,
                activity=activity,
                weeks=getattr(item, "teaching_weeks", ()),
                affected_assignment_rows=1,
                affected_occurrences=int(getattr(item, "affected_occurrences", 0) or 0),
                source_file=source_file,
                source_sheet=source_sheet,
                source_row=source_row,
                reason=reason,
                classification="Source data or fixed-session readiness",
                action="Correct or clarify the authoritative source row, then rerun the scheduler.",
                submission_scope=_submission_scope(programme, source_file, ready_programmes),
            )
        )

    search_rows: dict[str, dict[str, object]] = {}
    for assignment in assignments:
        if assignment.room is not None and assignment.timeslot is not None:
            continue
        course = assignment.course
        reasons = list(assignment.hard_violations) or ["Unscheduled without recorded reason"]
        classification, action = _recommended_search_action(reasons)
        issue_id = _issue_id(
            "search",
            course.source_file,
            course.source_sheet,
            course.source_row,
            course.module_code,
            course.activity,
            course.prog_yr,
            tuple(course.teaching_weeks),
        )
        if issue_id in search_rows:
            search_rows[issue_id]["Affected Assignment Rows"] = int(
                search_rows[issue_id]["Affected Assignment Rows"] or 0
            ) + 1
            continue
        search_rows[issue_id] = _base_queue_row(
                issue_id=issue_id,
                category="Scheduler search failure",
                severity="BLOCKING",
                programme_year=course.prog_yr,
                module=course.module_code,
                activity=course.activity,
                weeks=course.teaching_weeks,
                affected_assignment_rows=1,
                affected_occurrences="",
                source_file=course.source_file,
                source_sheet=course.source_sheet,
                source_row=course.source_row,
                reason=" | ".join(reasons),
                classification=classification,
                action=action,
                submission_scope=_submission_scope(course.prog_yr, course.source_file, ready_programmes),
            )
    rows.extend(search_rows.values())

    remark_counts: Counter[tuple[object, ...]] = Counter()
    for assignment in assignments:
        course = assignment.course
        requirements = course_remark_requirements(course)
        if requirements.needs_manual_review:
            remark_counts[
                (
                    course.source_file,
                    course.source_sheet,
                    course.source_row,
                    course.module_code,
                    course.activity,
                    course.prog_yr,
                    str(course.remarks or ""),
                )
            ] += 1

    seen_remarks: set[tuple[object, ...]] = set()
    for assignment in assignments:
        course = assignment.course
        requirements = course_remark_requirements(course)
        if not requirements.needs_manual_review:
            continue
        key = (
            course.source_file,
            course.source_sheet,
            course.source_row,
            course.module_code,
            course.activity,
            course.prog_yr,
            str(course.remarks or ""),
        )
        if key in seen_remarks:
            continue
        seen_remarks.add(key)
        reason = requirements.review_reason or "The scheduling remark is not safely representable as an automatic rule."
        rows.append(
            _base_queue_row(
                issue_id=_issue_id("remark", *key),
                category="Special request review",
                severity="REVIEW",
                programme_year=course.prog_yr,
                module=course.module_code,
                activity=course.activity,
                weeks=course.teaching_weeks,
                affected_assignment_rows=remark_counts[key],
                affected_occurrences="",
                source_file=course.source_file,
                source_sheet=course.source_sheet,
                source_row=course.source_row,
                reason=f"{course.remarks} | {reason}" if course.remarks else reason,
                classification="Ambiguous or unsupported scheduling remark",
                action="Confirm the intent; encode it in supported structured fields or an explicit approved remark, then rerun.",
                submission_scope=_submission_scope(course.prog_yr, course.source_file, ready_programmes),
            )
        )

    return sorted(rows, key=lambda row: (str(row["Category"]), str(row["Programme/Year"]), str(row["Module"]), str(row["Issue ID"])))


def _check_row(scope: str, check: str, passed: bool, actual: object, required: object, explanation: str) -> dict[str, object]:
    """Return one upload-approval check row."""
    return {
        "Scope": scope,
        "Check": check,
        "Status": "PASS" if passed else "BLOCKED",
        "Actual": actual,
        "Required": required,
        "Explanation": explanation,
    }


def evaluate_upload_approval(
    assignments: list[Assignment],
    quarantined_requirements: list[object],
    programme_rows: list[dict[str, object]],
    *,
    template2_ready: bool,
    qualifying_programme_years: int,
    required_programme_years: int,
    submission_ready_programmes: set[str] | None = None,
    search_failure_occurrences: int | None = None,
    repair_proposals: list[RepairProposal] | None = None,
    repair_application_results: list[RepairApplicationResult] | None = None,
) -> UploadApprovalResult:
    """Calculate strict-output and full-Engineering upload approval statuses."""
    ready_programmes = submission_ready_programmes or set()
    queue_rows = build_resolution_queue(assignments, quarantined_requirements, ready_programmes)
    scheduled_hard = sum(
        len(assignment.hard_violations)
        for assignment in assignments
        if assignment.room is not None and assignment.timeslot is not None
    )
    quarantined_occurrences = sum(int(getattr(item, "affected_occurrences", 0) or 0) for item in quarantined_requirements)
    category_counts = Counter(str(row["Category"]) for row in queue_rows)
    fallback_search_failures = sum(
        int(row["Affected Assignment Rows"] or 0)
        for row in queue_rows
        if row["Category"] == "Scheduler search failure"
    )
    search_failures = fallback_search_failures if search_failure_occurrences is None else search_failure_occurrences
    submission_open = sum(1 for row in queue_rows if row["Submission Scope"] == "Yes")
    not_ready_programmes = sum(1 for row in programme_rows if row.get("Submission-Ready Status") != "PASS")

    strict_checks = [
        _check_row("Strict Template 2", "Scheduled hard-constraint safety", scheduled_hard == 0, scheduled_hard, 0, "No invalid scheduled row may be uploaded."),
        _check_row("Strict Template 2", "Template 2 workbook validation", template2_ready, "PASS" if template2_ready else "FAIL", "PASS", "Required columns, mappings, saved rows and duplicate checks must pass."),
        _check_row("Strict Template 2", "Minimum qualifying programme-years", qualifying_programme_years >= required_programme_years, qualifying_programme_years, f">= {required_programme_years}", "Only complete programme-years count toward the upload minimum."),
        _check_row("Strict Template 2", "Open issues in saved submission scope", submission_open == 0, submission_open, 0, "Critical remarks or exceptions for included programme-years require correction and a verified rerun."),
    ]
    full_checks = [
        _check_row("Full Engineering", "Scheduled hard-constraint safety", scheduled_hard == 0, scheduled_hard, 0, "Hard safety remains mandatory for the entire cluster."),
        _check_row("Full Engineering", "Quarantined occurrences", quarantined_occurrences == 0, quarantined_occurrences, 0, "Every quarantined source requirement must be corrected or formally clarified."),
        _check_row("Full Engineering", "Scheduler search failures", search_failures == 0, search_failures, 0, "Every schedulable occurrence must have a safe placement."),
        _check_row("Full Engineering", "Open special-request reviews", category_counts["Special request review"] == 0, category_counts["Special request review"], 0, "All unclear scheduling notes require confirmation."),
        _check_row("Full Engineering", "Programme-years not submission-ready", not_ready_programmes == 0, not_ready_programmes, 0, "Every Engineering programme-year must pass submission readiness."),
    ]
    strict_status = "PASS" if all(row["Status"] == "PASS" for row in strict_checks) else "BLOCKED"
    full_scope_status = "PASS" if all(row["Status"] == "PASS" for row in full_checks) else "BLOCKED"
    return UploadApprovalResult(
        strict_status=strict_status,
        full_scope_status=full_scope_status,
        open_items=len(queue_rows),
        submission_scope_open_items=submission_open,
        search_failure_occurrences=search_failures,
        queue_rows=tuple(queue_rows),
        check_rows=tuple([*strict_checks, *full_checks]),
        repair_proposals=tuple(repair_proposals or ()),
        repair_application_results=tuple(repair_application_results or ()),
    )


def _write_rows(worksheet, columns: list[str], rows: list[dict[str, object]]) -> None:
    """Write dictionaries to one worksheet with a stable column order."""
    worksheet.append(columns)
    for row in rows:
        worksheet.append([row.get(column, "") for column in columns])


def _style_sheet(worksheet, *, freeze: str = "A2") -> None:
    """Apply compact review-workbook formatting."""
    header_fill = PatternFill("solid", fgColor="AA1E35")
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    worksheet.freeze_panes = freeze
    worksheet.auto_filter.ref = worksheet.dimensions
    for column_cells in worksheet.columns:
        letter = column_cells[0].column_letter
        longest = max(len(str(cell.value or "")) for cell in column_cells[:200])
        worksheet.column_dimensions[letter].width = min(max(longest + 2, 12), 42)
    for row in worksheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _add_queue_validations(worksheet) -> None:
    """Add controlled staff-entry choices to the editable queue columns."""
    status_column = QUEUE_COLUMNS.index("Resolution Status") + 1
    verification_column = QUEUE_COLUMNS.index("Verification Result") + 1
    status_validation = DataValidation(type="list", formula1=f'"{",".join(RESOLUTION_STATUSES)}"', allow_blank=False)
    verification_validation = DataValidation(type="list", formula1=f'"{",".join(VERIFICATION_RESULTS)}"', allow_blank=False)
    worksheet.add_data_validation(status_validation)
    worksheet.add_data_validation(verification_validation)
    status_validation.add(f"{worksheet.cell(1, status_column).column_letter}2:{worksheet.cell(1, status_column).column_letter}10000")
    verification_validation.add(
        f"{worksheet.cell(1, verification_column).column_letter}2:{worksheet.cell(1, verification_column).column_letter}10000"
    )


def _add_repair_validations(worksheet) -> None:
    """Restrict repair decisions to explicit pending, accepted, or rejected states."""
    decision_column = REPAIR_PROPOSAL_COLUMNS.index("Decision") + 1
    validation = DataValidation(type="list", formula1=f'"{",".join(REPAIR_DECISIONS)}"', allow_blank=False)
    worksheet.add_data_validation(validation)
    letter = worksheet.cell(1, decision_column).column_letter
    validation.add(f"{letter}2:{letter}10000")


def export_exception_resolution_workbook(
    result: UploadApprovalResult,
    output_path: Path,
    *,
    run_id: str,
) -> None:
    """Export the controlled resolution queue and calculated upload gate."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    overview = workbook.active
    overview.title = "Overview"
    overview_rows = [
        {"Metric": "Run ID", "Value": run_id},
        {"Metric": "Strict Template 2 upload approval", "Value": result.strict_status},
        {"Metric": "Full Engineering upload approval", "Value": result.full_scope_status},
        {"Metric": "Open resolution items", "Value": result.open_items},
        {"Metric": "Open items in saved submission scope", "Value": result.submission_scope_open_items},
        {"Metric": "Authoritative scheduler search-failure occurrences", "Value": result.search_failure_occurrences},
        {"Metric": "Hard-safe repair proposals", "Value": len(result.repair_proposals)},
        {
            "Metric": "Approved repairs applied on this run",
            "Value": sum(1 for item in result.repair_application_results if item.status == "APPLIED"),
        },
        {
            "Metric": "Approved repairs rejected on this run",
            "Value": sum(1 for item in result.repair_application_results if item.status == "REJECTED"),
        },
        {"Metric": "Operating rule", "Value": "Correct authoritative source data and rerun; never edit generated timetable rows to bypass validation."},
    ]
    _write_rows(overview, ["Metric", "Value"], overview_rows)

    instructions = workbook.create_sheet("Instructions")
    instruction_rows = [
        {"Step": 1, "Action": "Filter Resolution Queue to OPEN items and assign an owner."},
        {"Step": 2, "Action": "Confirm the issue with the programme, tutor or facilities owner."},
        {"Step": 3, "Action": "Record the proposed correction and approval evidence in the editable columns."},
        {"Step": 4, "Action": "For source issues, apply the approved correction to the authoritative consolidated or fixed-session workbook."},
        {"Step": 5, "Action": "For a Repair Proposal, review every move and set Decision to ACCEPTED only with an approver name."},
        {"Step": 6, "Action": "Select this workbook as the approved-repair input for a fresh run. Editing it alone never changes a timetable."},
        {"Step": 7, "Action": "Review Repair Application Audit. Stale or hard-unsafe approvals are rejected automatically."},
        {"Step": 8, "Action": "Upload only when the relevant approval scope and Template 2 validation both show PASS."},
    ]
    _write_rows(instructions, ["Step", "Action"], instruction_rows)

    queue = workbook.create_sheet("Resolution Queue")
    _write_rows(queue, QUEUE_COLUMNS, list(result.queue_rows))
    _add_queue_validations(queue)

    repairs = workbook.create_sheet("Repair Proposals")
    _write_rows(repairs, REPAIR_PROPOSAL_COLUMNS, repair_proposal_rows(list(result.repair_proposals), run_id))
    _add_repair_validations(repairs)

    repair_audit = workbook.create_sheet("Repair Application Audit")
    _write_rows(
        repair_audit,
        REPAIR_APPLICATION_COLUMNS,
        repair_application_rows(list(result.repair_application_results)),
    )

    approval = workbook.create_sheet("Upload Approval")
    check_columns = ["Scope", "Check", "Status", "Actual", "Required", "Explanation"]
    _write_rows(approval, check_columns, list(result.check_rows))

    for worksheet in workbook.worksheets:
        _style_sheet(worksheet)
    workbook.save(output_path)
