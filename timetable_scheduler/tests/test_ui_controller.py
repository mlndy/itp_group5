"""Headless tests for the desktop UI controller."""

from __future__ import annotations

from pathlib import Path
from threading import Event
from types import SimpleNamespace

from openpyxl import Workbook

import ui.controller as controller_module
from data.fixed_sessions import FixedSessionLoaderReport
from data.models import Course, FixedSession
from engine.repair_advisor import REPAIR_PROPOSAL_COLUMNS
from pipeline import PipelineOptions, PipelineResult
from ui.controller import TimetableUIController, ValidationResult, build_default_ui_options


def write_schedule_workbook(path: Path, rows: list[list[object]] | None = None) -> None:
    """Create a minimal consolidated schedule workbook for loader-backed tests."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Module"
    worksheet.append(["Prog/Yr", "Class Size", "Module Code", "Activity", "Delivery Mode", "Teaching Weeks"])
    data_rows = [["ENG1", 30, "ENG1001", "Lecture", "F2F", "1-2"]] if rows is None else rows
    for row in data_rows:
        worksheet.append(row)
    workbook.save(path)


def write_template2_output_workbook(path: Path) -> None:
    """Create a small proposed-timetable output workbook."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Timetable"
    worksheet.append(["Module", "Class Type", "Template", "Group", "Day", "Start", "End", "Room1", "Staff1", "Tri Week", "Activity Hostkey"])
    worksheet.append(["ENG1001", "Lecture", 1, "All", "Mon", "0900", "1100", "R1", "Tutor", "1,2", "ENG1001-LEC"])
    workbook.save(path)


def make_result(tmp_path: Path) -> PipelineResult:
    """Create a small pipeline result for controller tests."""
    output_paths: dict[str, Path] = {}
    for key, filename in {
        "proposed_timetable": "Proposed_Timetable.xlsx",
        "submission_ready_timetable": "Template2_Submission_Ready.xlsx",
        "template2_all_valid_timetable": "Template2_All_Valid_Scheduled_Rows.xlsx",
        "template2_submission_validation": "template2_submission_validation.xlsx",
        "template2_visuals": "Template2_With_Visuals.xlsx",
        "proposed_template2": "Template2.xlsx",
        "stakeholder_views": "stakeholder_views.xlsx",
        "run_summary": "run_summary.xlsx",
        "exception_resolution": "exception_resolution_and_upload_approval.xlsx",
        "programme_visuals": "Programme_Timetable_Visuals.xlsx",
        "tutor_visuals": "Tutor_Timetable_Visuals.xlsx",
        "room_visuals": "Room_Timetable_Visuals.xlsx",
        "output_folder": "outputs",
    }.items():
        path = tmp_path / filename
        if key == "output_folder":
            path.mkdir()
        else:
            path.write_text("placeholder", encoding="utf-8")
        output_paths[key] = path
    return PipelineResult(
        required_occurrences=2777,
        scheduled_occurrences=2747,
        unscheduled_occurrences=30,
        coverage_percent=98.919,
        scheduled_hard_violations=0,
        online_required=813,
        online_scheduled=813,
        dsc_included=True,
        validation_passed=True,
        optimisation_status="Skipped",
        output_paths=output_paths,
        selected_scheduled_occurrences=93,
        selected_schedulable_coverage_percent=100.0,
        input_requirement_rows=18,
        scheduled_requirement_rows=93,
        input_rows_needing_review=2,
        recorded_teaching_occurrences=93,
        input_course_records=18,
        consolidated_course_requirements=18,
        scheduling_assignments=95,
        scheduled_assignments=93,
        assignments_needing_review=2,
        scheduled_teaching_occurrences=93,
        quarantined_teaching_occurrences=0,
        scheduler_search_failures=0,
        strict_upload_status="BLOCKED",
        full_scope_upload_status="BLOCKED",
        open_resolution_items=2,
        qualifying_programme_years=1,
        required_programme_years=20,
        template2_readiness_status="FAIL",
    )


def test_validate_consolidated_schedule_loads_workbook(monkeypatch, tmp_path: Path) -> None:
    """A real workbook with scheduling rows should validate successfully."""
    input_file = tmp_path / "schedule.xlsx"
    write_schedule_workbook(input_file)
    monkeypatch.setattr(
        TimetableUIController,
        "_validate_fixed_readiness",
        lambda self, courses: ValidationResult(True, "Input ready"),
    )
    controller = TimetableUIController(file_opener=lambda path: None)

    result = controller.validate_consolidated_schedule(input_file)

    assert result.valid
    assert result.message == "Schedule selected"


def test_validate_consolidated_schedule_rejects_directory(tmp_path: Path) -> None:
    """The UI should accept one Excel workbook, not a directory."""
    controller = TimetableUIController(file_opener=lambda path: None)

    result = controller.validate_consolidated_schedule(tmp_path)

    assert not result.valid
    assert result.message == "Select a valid Excel workbook"


def test_validate_consolidated_schedule_rejects_empty_workbook(tmp_path: Path) -> None:
    """A workbook with no parsed course rows should produce a concise error."""
    input_file = tmp_path / "empty.xlsx"
    write_schedule_workbook(input_file, rows=[])
    controller = TimetableUIController(file_opener=lambda path: None)

    result = controller.validate_consolidated_schedule(input_file)

    assert not result.valid
    assert result.message == "The selected workbook contains no scheduling records"


def test_validate_consolidated_schedule_rejects_non_excel_file(tmp_path: Path) -> None:
    """Only xlsx and xlsm workbooks should pass UI path validation."""
    input_file = tmp_path / "schedule.csv"
    input_file.write_text("not excel", encoding="utf-8")
    controller = TimetableUIController(file_opener=lambda path: None)

    result = controller.validate_consolidated_schedule(input_file)

    assert not result.valid
    assert result.message == "Select a valid Excel workbook"


def test_build_default_ui_options_uses_validated_engineering_defaults(tmp_path: Path) -> None:
    """The simplified UI should centralise its fixed Engineering options."""
    input_file = tmp_path / "schedule.xlsx"

    options = build_default_ui_options(input_file)

    assert options.scope == "eng"
    assert options.consolidated_schedule_path == input_file
    assert options.input_path is None
    assert options.input_mode == "selected_workbook"
    assert options.room_path is None
    assert options.run_optimisation is True
    assert options.max_iterations == 5
    assert options.optimisation_time_limit == 120
    assert options.optimisation_patience == 2
    assert options.max_candidate_patterns == 300
    assert options.max_retry_assignments == 50
    assert options.progress_interval == 25
    assert options.skip_unscheduled_diagnostics is True
    assert options.audit_demand_metrics is True
    assert options.approved_repair_proposals_path is None


def test_validate_repair_workbook_requires_explicit_acceptance(tmp_path: Path) -> None:
    """The UI should accept only proposal workbooks with an explicit accepted row."""
    repair_file = tmp_path / "repairs.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Repair Proposals"
    sheet.append(REPAIR_PROPOSAL_COLUMNS)
    row = {"Proposal ID": "RP-1", "Decision": "PENDING", "Approved By": "Scheduler A"}
    sheet.append([row.get(column, "") for column in REPAIR_PROPOSAL_COLUMNS])
    workbook.save(repair_file)
    controller = TimetableUIController(file_opener=lambda path: None)

    pending = controller.validate_repair_workbook(repair_file)
    assert not pending.valid

    sheet.cell(2, REPAIR_PROPOSAL_COLUMNS.index("Decision") + 1, "ACCEPTED")
    workbook.save(repair_file)
    accepted = controller.validate_repair_workbook(repair_file)

    assert accepted.valid
    assert "1 approved" in accepted.message


def test_build_default_ui_options_passes_approved_repair_path(tmp_path: Path) -> None:
    """The selected approval workbook should reach the reusable pipeline options."""
    input_file = tmp_path / "schedule.xlsx"
    repair_file = tmp_path / "repairs.xlsx"

    options = build_default_ui_options(input_file, repair_file)

    assert options.approved_repair_proposals_path == repair_file


def test_controller_rejects_template2_output_as_input(tmp_path: Path) -> None:
    """The UI should not accept a generated timetable as input."""
    input_file = tmp_path / "maybe_schedule.xlsx"
    write_template2_output_workbook(input_file)
    controller = TimetableUIController(file_opener=lambda path: None)

    result = controller.validate_consolidated_schedule(input_file)

    assert not result.valid
    assert result.message == "This workbook appears to be a generated timetable.\nPlease select the consolidated schedule."


def test_controller_calls_pipeline_service_with_valid_workbook(monkeypatch, tmp_path: Path) -> None:
    """The controller should call the injected pipeline runner after validation."""
    input_file = tmp_path / "schedule.xlsx"
    write_schedule_workbook(input_file)
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        TimetableUIController,
        "_validate_fixed_readiness",
        lambda self, courses: ValidationResult(True, "Input ready"),
    )

    def runner(options: PipelineOptions, progress_callback, cancel_event: Event | None) -> PipelineResult:
        captured["options"] = options
        if progress_callback:
            progress_callback("Loading input")
        return make_result(tmp_path)

    controller = TimetableUIController(pipeline_runner=runner, file_opener=lambda path: None)
    messages: list[str] = []

    result = controller.run_pipeline(build_default_ui_options(input_file), progress_callback=messages.append)

    assert result.success
    assert result.result is not None
    assert captured["options"].consolidated_schedule_path == input_file
    assert messages == ["Loading input"]


def test_fixed_readiness_is_scoped_to_selected_courses(monkeypatch) -> None:
    """Bundled fixed sessions outside the selected workbook scope should not block UI validation."""
    selected_course = Course(
        module_code="DSC1001",
        activity="Lecture",
        prog_yr="DSC/YR 1",
        class_size=80,
        delivery_mode="online",
        teaching_weeks=[1],
        week_pattern="custom",
        staff_ids=["T1"],
        duration_hrs=2,
    )
    in_scope = FixedSession(
        programme_year="DSC/YR 1",
        module_code="DSC1001",
        group_id="DSC/YR 1",
        group_size=80,
        day="Monday",
        start_time="09:00",
        duration_hours=2,
        teaching_weeks=(1,),
        locations=("ONLINE_ROOM",),
        staff_ids=("T1",),
        staff_names=("Tutor",),
        source_file="fixed.xlsx",
        source_sheet="DSC",
        source_row=2,
    )
    out_of_scope = FixedSession(
        programme_year="CVE/YR 1",
        module_code="CVE1001",
        group_id="CVE/YR 1",
        group_size=80,
        day="Monday",
        start_time="09:00",
        duration_hours=2,
        teaching_weeks=(1,),
        locations=("ROOM",),
        staff_ids=("T2",),
        staff_names=("Other",),
        source_file="fixed.xlsx",
        source_sheet="CVE",
        source_row=3,
    )
    report = FixedSessionLoaderReport(
        workbook_path="fixed.xlsx",
        source_rows=2,
        audit_rows=[
            {
                "source workbook": "fixed.xlsx",
                "source sheet": "DSC",
                "source row": 2,
                "programme/year": "DSC/YR 1",
                "module code": "DSC1001",
                "loader status": "loaded",
            },
            {
                "source workbook": "fixed.xlsx",
                "source sheet": "CVE",
                "source row": 3,
                "programme/year": "CVE/YR 1",
                "module code": "CVE1001",
                "loader status": "loaded",
            },
        ],
    )
    captured: dict[str, list[str] | int] = {}

    monkeypatch.setattr(controller_module, "load_rooms_from_csv", lambda path: [])
    monkeypatch.setattr(controller_module, "load_fixed_sessions", lambda path: ([in_scope, out_of_scope], report))
    monkeypatch.setattr(controller_module, "export_fixed_sessions_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr(controller_module, "export_fixed_reconciliation_report", lambda *args, **kwargs: None)
    monkeypatch.setattr(controller_module, "export_input_readiness_report", lambda *args, **kwargs: None)
    monkeypatch.setattr(controller_module, "export_fixed_issue_workbooks", lambda **kwargs: None)
    monkeypatch.setattr(controller_module, "create_fixed_assignments", lambda sessions, rooms: ([], []))
    monkeypatch.setattr(controller_module, "validate_fixed_assignments", lambda assignments: [])
    monkeypatch.setattr(
        controller_module,
        "reconcile_fixed_sessions",
        lambda sessions, courses, fixed_report: (
            captured.update(
                {
                    "modules": [session.module_code for session in sessions],
                    "audit_rows": len(fixed_report.audit_rows),
                }
            )
            or SimpleNamespace()
        ),
    )
    monkeypatch.setattr(
        controller_module,
        "build_guarded_generation_state",
        lambda **kwargs: SimpleNamespace(global_errors=[], quarantined_requirements=[]),
    )
    monkeypatch.setattr(
        controller_module,
        "build_input_readiness_result",
        lambda **kwargs: SimpleNamespace(ready=True, message="Input ready"),
    )

    status = TimetableUIController(file_opener=lambda path: None)._validate_fixed_readiness([selected_course])

    assert status.valid
    assert captured["modules"] == ["DSC1001"]
    assert captured["audit_rows"] == 1


def test_pipeline_result_maps_to_simple_display_values(tmp_path: Path) -> None:
    """Display labels should be concise and exclude technical report details."""
    controller = TimetableUIController(file_opener=lambda path: None)

    values = controller.display_values(make_result(tmp_path))

    assert values["Coverage of schedulable teaching occurrences"] == "100.00%"
    assert values["Template 2 readiness"] == "1 / 20 ready (FAIL)"
    assert values["Scheduled teaching occurrences"] == "93"
    assert values["Scheduling requirements needing review"] == "2"
    assert values["Scheduler placement failures"] == "0"
    assert values["Hard conflicts"] == "0"
    assert values["Validated upload approval"] == "BLOCKED"
    assert values["Full Engineering upload approval"] == "BLOCKED"
    assert values["Visual timetable status"] == "Created"
    assert "DSC inclusion" not in values


def test_friendly_output_keys_map_to_expected_files(tmp_path: Path) -> None:
    """Plain-language output actions should open the correct pipeline outputs."""
    opened: list[str] = []
    result = make_result(tmp_path)
    controller = TimetableUIController(file_opener=opened.append)

    actions = controller.output_actions()
    assert actions["all_valid_timetable"].output_key == "template2_all_valid_timetable"
    assert actions["all_valid_timetable"].label == "Open All Valid Template 2"
    assert actions["proposed_timetable"].label == "Open Detailed Proposed Timetable"
    assert actions["submission_ready_timetable"].output_key == "submission_ready_timetable"
    assert actions["submission_ready_timetable"].label == "Open Strict Upload Template 2"
    assert actions["template2_visuals"].output_key == "template2_visuals"
    assert "Companion workbook" in actions["template2_visuals"].description
    assert actions["template2_readiness"].output_key == "template2_submission_validation"
    assert actions["programme_visuals"].label == "Open Programme Timetables"
    assert actions["tutor_visuals"].label == "Open Tutor Timetables"
    assert actions["room_visuals"].label == "Open Room Timetables"
    assert actions["special_requests"].label == "Review Special Requests"
    assert actions["resolution_workflow"].output_key == "exception_resolution"
    status = controller.open_output(result, "unscheduled_review")

    assert status.valid
    assert status.message == "Open the Exception Queue sheet to review unresolved classes."
    assert opened == [str(result.output_paths["stakeholder_views"])]


def test_missing_output_file_is_handled_safely(tmp_path: Path) -> None:
    """Missing output paths should return a safe warning result."""
    result = make_result(tmp_path)
    result.output_paths["run_summary"] = tmp_path / "missing.xlsx"
    controller = TimetableUIController(file_opener=lambda path: None)

    opened = controller.open_output(result, "scheduling_summary")

    assert not opened.valid
    assert "missing" in opened.message.lower()
