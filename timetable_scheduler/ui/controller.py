"""Headless-friendly controller logic for the desktop UI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Callable

from config import (
    DEFAULT_COMMON_MODULE_FILE,
    DEFAULT_ENGINEERING_FOLDER,
    DEFAULT_FIXED_CONFLICT_TRIAGE_FILE,
    DEFAULT_FIXED_RECONCILIATION_FILE,
    DEFAULT_FIXED_RESOLUTION_AUDIT_FILE,
    DEFAULT_FIXED_RESOLUTION_TEMPLATE_FILE,
    DEFAULT_FIXED_ROOT_CAUSE_FILE,
    DEFAULT_FIXED_SESSION_FILE,
    DEFAULT_FIXED_SESSIONS_AUDIT_FILE,
    DEFAULT_INPUT_READINESS_REPORT_FILE,
    DEFAULT_LOCATION_MAPPING_EVIDENCE_FILE,
    DEFAULT_ROOM_FILE,
    DEFAULT_SUPERVISOR_CLARIFICATION_PACK_FILE,
    DEFAULT_SUPERVISOR_FIXED_QUERIES_FILE,
)
from data.fixed_sessions import export_fixed_sessions_audit, load_fixed_sessions
from data.loader import (
    ConsolidatedScheduleValidationError,
    LoaderReport,
    load_common_module_rules,
    load_rooms_from_csv,
    load_common_modules,
    load_consolidated_schedule,
)
from engine.fixed_reconciliation import export_fixed_reconciliation_report, reconcile_fixed_sessions
from engine.fixed_issue_analysis import export_fixed_issue_workbooks
from engine.fixed_scope import courses_cover_full_engineering_scope, filter_fixed_sessions_to_selected_scope
from engine.guarded_generation import build_guarded_generation_state
from engine.input_readiness import build_input_readiness_result, export_input_readiness_report
from engine.preflight_validator import partition_preflight_courses
from engine.repair_advisor import load_accepted_repair_rows
from generator.fixed_scheduler import create_fixed_assignments, validate_fixed_assignments
from pipeline import PipelineCancelled, PipelineOptions, PipelineResult, run_timetable_pipeline


@dataclass(slots=True)
class ValidationResult:
    """Result of validating a selected UI path or action."""

    valid: bool
    message: str


@dataclass(slots=True)
class ControllerRunResult:
    """Pipeline invocation result mapped for UI handling."""

    success: bool
    message: str
    result: PipelineResult | None = None


@dataclass(frozen=True, slots=True)
class OutputAction:
    """Plain-language output action shown in the UI."""

    label: str
    description: str
    output_key: str
    success_message: str | None = None


PipelineRunner = Callable[[PipelineOptions, Callable[[str], None] | None, Event | None], PipelineResult]
FileOpener = Callable[[str], object]

EXCEL_EXTENSIONS = {".xlsx", ".xlsm"}

OUTPUT_ACTIONS: dict[str, OutputAction] = {
    "all_valid_timetable": OutputAction(
        label="Open All Valid Template 2",
        description="Review every hard-safe scheduled row in the official 16-sheet format.",
        output_key="template2_all_valid_timetable",
    ),
    "proposed_timetable": OutputAction(
        label="Open Detailed Proposed Timetable",
        description="Review unaggregated scheduled occurrences before Template 2 filtering.",
        output_key="proposed_timetable",
    ),
    "submission_ready_timetable": OutputAction(
        label="Open Strict Upload Template 2",
        description="Contains only complete programme-years; verify the minimum-20 result before upload.",
        output_key="submission_ready_timetable",
    ),
    "template2_visuals": OutputAction(
        label="Open Review Workbook With Visuals",
        description="Companion workbook with all hard-safe Template 2 rows and programme calendar views.",
        output_key="template2_visuals",
        success_message="Opened the all-valid Template 2 companion workbook with programme visuals.",
    ),
    "timetable_views": OutputAction(
        label="View Timetable Views",
        description="Review programme, tutor and room schedules.",
        output_key="stakeholder_views",
    ),
    "programme_visuals": OutputAction(
        label="Open Programme Timetables",
        description="Open calendar-style programme and year timetable views.",
        output_key="programme_visuals",
        success_message="Visual timetable files created. Opened Programme Timetables.",
    ),
    "tutor_visuals": OutputAction(
        label="Open Tutor Timetables",
        description="Open calendar-style tutor timetable views.",
        output_key="tutor_visuals",
        success_message="Visual timetable files created. Opened Tutor Timetables.",
    ),
    "room_visuals": OutputAction(
        label="Open Room Timetables",
        description="Open calendar-style room timetable views.",
        output_key="room_visuals",
        success_message="Visual timetable files created. Opened Room Timetables.",
    ),
    "unscheduled_review": OutputAction(
        label="Review Unscheduled Classes",
        description="See classes that still require manual scheduling.",
        output_key="stakeholder_views",
        success_message="Open the Exception Queue sheet to review unresolved classes.",
    ),
    "special_requests": OutputAction(
        label="Review Special Requests",
        description="See how scheduling remarks were interpreted and handled.",
        output_key="stakeholder_views",
        success_message="Open the Special Requests Review sheet to review interpreted remarks.",
    ),
    "scheduling_summary": OutputAction(
        label="View Scheduling Summary",
        description="Review coverage, validation checks and scheduling findings.",
        output_key="run_summary",
    ),
    "template2_readiness": OutputAction(
        label="Check Template 2 Readiness",
        description="Review qualifying programme-years, exclusions and the minimum-20 submission check.",
        output_key="template2_submission_validation",
    ),
    "resolution_workflow": OutputAction(
        label="Resolve Exceptions & Check Upload",
        description="Review exceptions, approve hard-safe repair proposals and check the upload gate.",
        output_key="exception_resolution",
        success_message="Opened the resolution queue and upload-approval checks.",
    ),
    "input_issues": OutputAction(
        label="Review Input Issues",
        description="Open the input readiness report.",
        output_key="input_readiness_report",
    ),
    "all_files": OutputAction(
        label="Open All Files",
        description="Open the folder containing all generated outputs.",
        output_key="output_folder",
    ),
}


def build_default_ui_options(
    consolidated_schedule_path: Path,
    approved_repair_proposals_path: Path | None = None,
) -> PipelineOptions:
    """Return the fixed validated Engineering options for the desktop UI."""
    return PipelineOptions(
        scope="eng",
        consolidated_schedule_path=consolidated_schedule_path,
        input_mode="selected_workbook",
        room_path=None,
        run_optimisation=True,
        max_iterations=5,
        optimisation_time_limit=120,
        optimisation_patience=2,
        max_candidate_patterns=300,
        max_retry_assignments=50,
        progress_interval=25,
        skip_unscheduled_diagnostics=True,
        audit_demand_metrics=True,
        approved_repair_proposals_path=approved_repair_proposals_path,
    )


class TimetableUIController:
    """Coordinate UI validation, pipeline execution, and output opening."""

    def __init__(
        self,
        pipeline_runner: PipelineRunner = run_timetable_pipeline,
        file_opener: FileOpener | None = None,
    ) -> None:
        self.pipeline_runner = pipeline_runner
        self.file_opener = file_opener or os.startfile  # type: ignore[attr-defined]

    def validate_consolidated_schedule(self, consolidated_schedule_path: Path | None) -> ValidationResult:
        """Validate one selected consolidated schedule workbook."""
        if consolidated_schedule_path is None:
            return ValidationResult(False, "Select a valid Excel workbook")
        if not consolidated_schedule_path.exists() or not consolidated_schedule_path.is_file():
            return ValidationResult(False, "Select a valid Excel workbook")
        if consolidated_schedule_path.suffix.lower() not in EXCEL_EXTENSIONS:
            return ValidationResult(False, "Select a valid Excel workbook")

        try:
            common_modules = load_common_modules(DEFAULT_COMMON_MODULE_FILE)
            courses = load_consolidated_schedule(
                consolidated_schedule_path,
                common_modules=common_modules,
                strict_teaching_week_dates=True,
            )
        except ConsolidatedScheduleValidationError as exc:
            return ValidationResult(False, str(exc))
        except Exception:
            return ValidationResult(False, "This workbook does not match the consolidated schedule format.")
        if not courses:
            return ValidationResult(False, "The selected workbook contains no scheduling records")
        if DEFAULT_FIXED_SESSION_FILE.exists():
            fixed_status = self._validate_fixed_readiness(courses)
            if not fixed_status.valid:
                return fixed_status
        return ValidationResult(True, "Schedule selected")

    def validate_repair_workbook(self, repair_path: Path | None) -> ValidationResult:
        """Validate an optional prior resolution workbook with accepted repairs."""
        if repair_path is None:
            return ValidationResult(True, "No approved repairs selected")
        if not repair_path.exists() or not repair_path.is_file() or repair_path.suffix.lower() not in EXCEL_EXTENSIONS:
            return ValidationResult(False, "Select a valid repair proposal workbook")
        try:
            accepted = load_accepted_repair_rows(repair_path)
        except (OSError, ValueError):
            return ValidationResult(False, "This workbook does not contain valid repair proposals")
        accountable = [row for row in accepted if str(row.get("Approved By") or "").strip()]
        if not accountable:
            return ValidationResult(False, "The repair workbook contains no accepted proposals")
        return ValidationResult(True, f"{len(accountable)} approved repair proposal(s) selected")

    def _validate_fixed_readiness(self, courses) -> ValidationResult:
        """Validate bundled fixed-session data for UI readiness."""
        try:
            rooms = load_rooms_from_csv(DEFAULT_ROOM_FILE)
            common_module_rules = load_common_module_rules(DEFAULT_COMMON_MODULE_FILE)
            validated_courses, preflight_quarantines, _preflight_issues = partition_preflight_courses(
                courses,
                rooms,
                common_module_rules,
            )
            fixed_sessions, fixed_loader_report = load_fixed_sessions(DEFAULT_FIXED_SESSION_FILE)
            if not courses_cover_full_engineering_scope(
                courses,
                DEFAULT_ENGINEERING_FOLDER,
                DEFAULT_FIXED_SESSION_FILE,
            ):
                fixed_sessions, fixed_loader_report, _scope_rows = filter_fixed_sessions_to_selected_scope(
                    fixed_sessions,
                    fixed_loader_report,
                    validated_courses,
                )
            export_fixed_sessions_audit(fixed_loader_report, DEFAULT_FIXED_SESSIONS_AUDIT_FILE)
            reconciliation_report = reconcile_fixed_sessions(fixed_sessions, validated_courses, fixed_loader_report)
            export_fixed_reconciliation_report(reconciliation_report, DEFAULT_FIXED_RECONCILIATION_FILE)
            fixed_assignments, mapping_issues = create_fixed_assignments(fixed_sessions, rooms)
            conflict_issues = validate_fixed_assignments(fixed_assignments)
            empty_report = LoaderReport()
            guarded_state = build_guarded_generation_state(
                courses=validated_courses,
                rooms_loaded=len(rooms),
                fixed_sessions=fixed_sessions,
                fixed_loader_report=fixed_loader_report,
                reconciliation_report=reconciliation_report,
                fixed_assignments=fixed_assignments,
                fixed_assignment_issues=mapping_issues + conflict_issues,
            )
            guarded_state.quarantined_requirements = [
                *preflight_quarantines,
                *guarded_state.quarantined_requirements,
            ]
            readiness = build_input_readiness_result(
                fixed_loader_report=fixed_loader_report,
                reconciliation_report=reconciliation_report,
                fixed_assignment_issues=mapping_issues + conflict_issues,
                loader_report=empty_report,
                global_errors=guarded_state.global_errors,
                quarantined_requirements=guarded_state.quarantined_requirements,
            )
            export_input_readiness_report(readiness, DEFAULT_INPUT_READINESS_REPORT_FILE)
            export_fixed_issue_workbooks(
                fixed_sessions=fixed_sessions,
                courses=validated_courses,
                assignments=fixed_assignments,
                rooms=rooms,
                loader_report=fixed_loader_report,
                reconciliation_report=reconciliation_report,
                mapping_issues=mapping_issues,
                conflict_issues=conflict_issues,
                root_cause_path=DEFAULT_FIXED_ROOT_CAUSE_FILE,
                conflict_triage_path=DEFAULT_FIXED_CONFLICT_TRIAGE_FILE,
                supervisor_queries_path=DEFAULT_SUPERVISOR_FIXED_QUERIES_FILE,
                location_evidence_path=DEFAULT_LOCATION_MAPPING_EVIDENCE_FILE,
                supervisor_pack_path=DEFAULT_SUPERVISOR_CLARIFICATION_PACK_FILE,
                resolution_template_path=DEFAULT_FIXED_RESOLUTION_TEMPLATE_FILE,
                resolution_audit_path=DEFAULT_FIXED_RESOLUTION_AUDIT_FILE,
            )
        except Exception:
            return ValidationResult(False, "Input validation failed. Review the input issue report.")
        return ValidationResult(readiness.ready, readiness.message)

    def run_pipeline(
        self,
        options: PipelineOptions,
        progress_callback: Callable[[str], None] | None = None,
        cancel_event: Event | None = None,
    ) -> ControllerRunResult:
        """Validate the selected workbook and invoke the reusable pipeline service."""
        validation = self.validate_consolidated_schedule(options.consolidated_schedule_path or options.input_path)
        if not validation.valid:
            return ControllerRunResult(False, validation.message)
        try:
            result = self.pipeline_runner(options, progress_callback, cancel_event)
        except PipelineCancelled as exc:
            return ControllerRunResult(False, str(exc))
        except Exception as exc:  # pragma: no cover - varied user files should still show concise messages
            return ControllerRunResult(False, f"Scheduling failed: {exc}")
        if not result.validation_passed:
            return ControllerRunResult(False, "Scheduling finished, but one or more output workbooks failed integrity validation.")
        return ControllerRunResult(True, "Timetable generation completed.", result)

    def display_values(self, result: PipelineResult) -> dict[str, str]:
        """Map pipeline result values to concise completion-screen text."""
        hard_conflicts = str(result.scheduled_hard_violations)
        coverage = result.selected_schedulable_coverage_percent or result.coverage_percent
        scheduled = result.scheduled_teaching_occurrences or result.selected_scheduled_occurrences or result.scheduled_occurrences
        review_rows = result.open_resolution_items or result.assignments_needing_review or result.input_rows_needing_review or 0
        search_failures = result.scheduler_search_failures if result.scheduler_search_failures else result.selected_search_failures
        return {
            "Coverage of schedulable teaching occurrences": f"{coverage:.2f}%",
            "Template 2 readiness": (
                f"{result.qualifying_programme_years:,} / {result.required_programme_years:,} ready "
                f"({result.template2_readiness_status})"
            ),
            "Scheduled teaching occurrences": f"{scheduled:,}",
            "Scheduling requirements needing review": f"{review_rows:,}",
            "Scheduler placement failures": f"{search_failures:,}",
            "Hard conflicts": hard_conflicts,
            "Validated upload approval": result.strict_upload_status,
            "Full Engineering upload approval": result.full_scope_upload_status,
            "Visual timetable status": "Created"
            if {"programme_visuals", "tutor_visuals", "room_visuals", "template2_visuals"} <= set(result.output_paths)
            else "Not created",
        }

    def output_actions(self) -> dict[str, OutputAction]:
        """Return plain-language output actions in display order."""
        return OUTPUT_ACTIONS.copy()

    def open_output(self, result: PipelineResult | None, key: str) -> ValidationResult:
        """Open an output file/folder when present, returning a safe status."""
        if result is None:
            return ValidationResult(False, "No completed run is available yet.")
        action = OUTPUT_ACTIONS.get(key)
        output_key = action.output_key if action else key
        path = result.output_paths.get(output_key)
        if path is None:
            return ValidationResult(False, f"No output path is registered for {output_key}.")
        if not path.exists():
            return ValidationResult(False, f"Output file is missing: {path}")
        self.file_opener(str(path))
        if action and action.success_message:
            return ValidationResult(True, action.success_message)
        return ValidationResult(True, f"Opened {path.name if path.is_file() else path}.")
