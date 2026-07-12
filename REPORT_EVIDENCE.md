# Report Evidence

## Current Report PDF Update Map

The supplied `DSC2204_ITP_Group5_Report.pdf` was exported before the latest requirements-alignment validation. Its design and responsible-AI appendix remain usable, but the following pages contain superseded release figures:

| Printed page | Required focused update |
| --- | --- |
| 5 | In the Abstract, replace `3562 / 239 / 3323 / 3214 / 96.72% / 23 programme-years` with `3670 / 314 / 3356 / 3267 / 97.35% / 20 programme-years`. |
| 7 | Update the executive-summary metrics and Template 2 counts to the current validation record below. |
| 11 and 13 | Reconcile recorded demand as `3670 = 314 quarantined + 3356 schedulable`, and schedulable demand as `3356 = 3267 scheduled + 89 search failures`. |
| 17 | Replace `314 tests` with `339 tests`; replace the run ID with `20260711_213010_ca078c`; update Table 8 scheduling totals. |
| 18 | Update the outcome table and chart to `3267 scheduled`, `89 search failures`, `314 quarantined`, `403 unresolved`, `97.35%` schedulable coverage and `89.02%` total coverage. Keep the fixed-session submetrics `834 / 595 / 239` unchanged. Update Template 2 to `20` qualifying programme-years, `195` strict rows and `3039` all-valid rows. |
| 19 | Update the evidence table and effectiveness discussion to the same current metrics. State that meeting exactly `20` qualifying programme-years satisfies the required minimum; do not claim `23`. |
| 23 | Update the conclusion to the current validation record and describe the separate `Template2_With_Visuals.xlsx` companion output. |
| 26 | In the AI governance table, replace the old frozen-run figures with `3267 scheduled`, `314 quarantined`, `89 search failures` and `20` qualifying programme-years. |

The focused implementation additions since that PDF export are authoritative root-`Data/` input handling, stronger upload-boundary traceability, calendar-aware demand validation, evidence-based common-module handling, corrected remarks reconciliation, the separate visual Template 2 companion workbook, the refined staged desktop workflow, and the controlled exception-resolution and upload-approval workbook. These changes preserve zero scheduled hard violations and do not change the official Template 2 workbook structure.

## Current Completeness-Gate Evidence

The current evidence is produced by the Engineering guarded-generation run. It validates scheduling safety, fixed-session handling, stakeholder visual timetable exports and the stricter Template 2 completeness gate.

Final scheduling evidence:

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

The report should use `97.35%` as the scheduling-performance coverage because it measures scheduled occurrences against schedulable demand. The `89.02%` total-recorded-demand figure includes quarantined input records and should be explained as an input-quality and readiness measure.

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

Template 2 structural readiness passes at the required minimum of `20` programme-year schedules. Operational upload approval remains separately blocked while critical special requests in the saved scope are open. Unresolved demand is still reported rather than hidden or forced into the upload workbook.

Evidence workbooks:

- `timetable_scheduler/output_files/final_timetable_engineering_cluster.xlsx`
- `timetable_scheduler/output_files/Template2_All_Valid_Scheduled_Rows.xlsx`
- `timetable_scheduler/output_files/Template2_Submission_Ready.xlsx`
- `timetable_scheduler/output_files/Template2_With_Visuals.xlsx`
- `timetable_scheduler/generated/template2_submission_validation.xlsx`
- `timetable_scheduler/generated/template2_programme_year_reconciliation.xlsx`
- `timetable_scheduler/generated/template2_exclusion_audit.xlsx`
- `timetable_scheduler/generated/guarded_generation_report.xlsx`
- `timetable_scheduler/generated/exception_resolution_and_upload_approval.xlsx`

## Visual Timetable Evidence

The scheduler exports calendar-style programme, tutor and room views from validated scheduled assignments. This is an output feature only; it does not reinterpret requirements, rerun the scheduler, change fixed-session handling or modify Template 2.

```text
Programme visual sheets: 98
Tutor visual sheets: 239
Room visual sheets: 48
Programme visual entries: 750
Tutor visual entries: 627
Room visual entries: 544
Missing visual entries: 0
Unexpected visual entries: 0
Invalid overlaps: 0
Visual export status: PASS
```

Evidence workbooks:

- `timetable_scheduler/output_files/Programme_Timetable_Visuals.xlsx`
- `timetable_scheduler/output_files/Tutor_Timetable_Visuals.xlsx`
- `timetable_scheduler/output_files/Room_Timetable_Visuals.xlsx`
- `timetable_scheduler/generated/timetable_visualisation_validation.xlsx`

Visual entries exceed proposed timetable rows because one scheduled assignment may appear in multiple stakeholder views.

## Final Validation Record

The Template 2 all-years hotfix branch was tested with a regenerated guarded Engineering run. The direct saved-workbook audit produced these headline metrics:

```text
Total teaching occurrences: 3670
Schedulable occurrences: 3356
Quarantined input occurrences: 314
Scheduled occurrences: 3267
Scheduler search failures: 89
Scheduled hard-constraint violations: 0
Submission-ready Template 2 rows: 195
Qualifying submission-ready programme-years: 20
Template 2 readiness: PASS
Visual export status: PASS
```

Current clean source package after repository cleanup:

```text
File: dist/itp_group5_prototype_v1.1.0.zip
Files: 171
Size: 4.70 MB
Legacy input mirror entries: 0
Generated output entries: 0
```

Record the final SHA-256 externally after the last package build; embedding a package hash inside a file contained by that same package would invalidate it. Do not reuse hashes from earlier all-years or completeness-gate runs.

## Project Narrative For Report

The prototype is intended to improve the quality of life of timetabling staff by automating repetitive placement, checking, formatting and reporting work while keeping staff in control of exceptions and final approval.

Do not claim global optimality or exact time savings. The results demonstrate the potential to reduce manual effort, but no formal timing study was performed.

## Historical Evidence

Earlier pre-fixed-session v1.0 validation produced `2777` required occurrences, `2747` scheduled occurrences, `30` unscheduled occurrences and `98.92%` baseline coverage. These values should be labelled as historical development evidence, not the final v1.1 result.
