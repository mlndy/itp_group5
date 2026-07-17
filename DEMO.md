# Demo Guide

## Local Setup

Run from Windows PowerShell at the repository root:

```powershell
cd C:\Users\Admin\Documents\GitHub\itp_group5
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Test Command

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result:

```text
344 passed
```

## Engineering Demo Command

Run from Windows PowerShell:

```powershell
cd C:\Users\Admin\Documents\GitHub\itp_group5\timetable_scheduler
..\.venv\Scripts\python.exe main.py --scope eng --skip-optimisation --max-candidate-patterns 300 --max-retry-assignments 50 --skip-unscheduled-diagnostics --progress-interval 25 --audit-demand-metrics
```

## Expected Engineering Result

```text
Total teaching occurrences: 3670
Schedulable occurrences: 3356
Quarantined input occurrences: 314
Scheduled occurrences: 3267
Scheduler search failures: 89
Scheduled hard-constraint violations: 0
Coverage of schedulable demand: 97.35%
Coverage of total recorded demand: 89.02%
```

The main feasibility success metric is `0` scheduled hard-constraint violations. The primary scheduling-performance metric is `97.35%` coverage of schedulable demand.

The `89.02%` total-recorded-demand figure includes quarantined input records. Those records are deliberately reported for staff review and are not hidden as scheduled classes.

## Template 2 Evidence

```text
Proposed timetable rows: 3065
All-valid scheduled Template 2 rows: 3039
Submission-ready Template 2 rows: 195
Template 2 invalid rows: 0
Qualifying submission-ready programme-years: 20
Minimum required programme-year schedules: 20
Template 2 readiness: PASS
```

The saved submission-ready workbook is intentionally strict. Its structural and programme-completeness validation passes, but the separate operational upload gate remains `BLOCKED` until open special requests in the saved scope are confirmed and verified by a rerun.

Open:

- `timetable_scheduler/output_files/final_timetable_engineering_cluster.xlsx`
- `timetable_scheduler/output_files/Template2_All_Valid_Scheduled_Rows.xlsx`
- `timetable_scheduler/output_files/Template2_Submission_Ready.xlsx`
- `timetable_scheduler/output_files/Template2_With_Visuals.xlsx`
- `timetable_scheduler/generated/template2_submission_validation.xlsx`
- `timetable_scheduler/generated/template2_programme_year_reconciliation.xlsx`
- `timetable_scheduler/generated/template2_exclusion_audit.xlsx`
- `timetable_scheduler/generated/exception_resolution_and_upload_approval.xlsx`

## Exception Resolution And Upload Approval

Open `exception_resolution_and_upload_approval.xlsx` after the run.

- `Overview` distinguishes validated saved-output approval from full Engineering-cluster approval.
- `Resolution Queue` combines input quarantines, scheduler search failures and unclear special requests with source-row evidence and controlled staff-entry fields.
- `Upload Approval` shows the exact PASS or BLOCKED checks for each scope.
- Changing a queue status does not edit the timetable. Staff must correct the authoritative source workbook and rerun.

For the current dataset, hard safety and Template 2 validation pass, while both upload gates are expected to remain `BLOCKED` because unresolved source records, search failures and special-request confirmations remain visible. This is a controlled operational outcome, not a hidden scheduling success.

## Visual Timetable Outputs

The scheduler automatically exports calendar-style programme, tutor and room timetable views from the validated scheduled assignments.

These are supplementary operational outputs:

- `timetable_scheduler/output_files/Programme_Timetable_Visuals.xlsx`
- `timetable_scheduler/output_files/Tutor_Timetable_Visuals.xlsx`
- `timetable_scheduler/output_files/Room_Timetable_Visuals.xlsx`
- `timetable_scheduler/generated/timetable_visualisation_validation.xlsx`

Expected visual evidence:

```text
Programme visual sheets: 98
Tutor visual sheets: 239
Room visual sheets: 48
Missing visual entries: 0
Unexpected visual entries: 0
Invalid overlaps: 0
Visual export status: PASS
```

## How To Read The Engineering Result

- Scheduled hard-constraint violations = `0` is the main feasibility success metric.
- Unscheduled assignments and quarantined records are intentionally reported, not hidden.
- Quarantined input occurrences are source records that need clarification or correction before scheduling.
- Scheduler search failures are schedulable occurrences the heuristic could not place within the configured search.
- Programme, tutor and room visual workbooks are review views, not separate schedules.
- `Validation Checks`, `guarded_generation_report.xlsx`, `template2_submission_validation.xlsx` and `timetable_visualisation_validation.xlsx` are the evidence pages for report and presentation use.
- `exception_resolution_and_upload_approval.xlsx` is the final staff decision page before any internal-system handoff.

## Troubleshooting

- Activate or call the project virtual environment before running commands.
- Run pytest from the repository root for final validation.
- Generated folders such as `timetable_scheduler/generated/`, `timetable_scheduler/output_files/` and `dist/` should not be committed.
- After the CLI demo run, validate that exact evidence with `..\.venv\Scripts\python.exe validate_release.py --current-outputs` from `timetable_scheduler/`.
