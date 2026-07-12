# Assessment Evidence Package

This package contains generated output workbooks from the current Engineering Timetable Scheduler completeness-gate validation run.

## Official Timetable Outputs

- `final_timetable_engineering_cluster.xlsx`: proposed Engineering cluster timetable containing the valid generated assignments from the validated schedule.
- `Template2_Submission_Ready.xlsx`: strict Template 2 workbook containing only validated rows from complete submission-ready programme-year schedules.

## Supplementary Visual Timetables

- `Programme_Timetable_Visuals.xlsx`: programme-year timetable views for stakeholder review.
- `Tutor_Timetable_Visuals.xlsx`: tutor timetable views for workload and clash review.
- `Room_Timetable_Visuals.xlsx`: room timetable views for venue utilisation review.

The visual workbooks are supplementary. They are generated from validated scheduled assignments and do not alter Template 2.

## Validation Evidence

- `guarded_generation_report.xlsx`: demand split, quarantined records, search failures, programme completeness and guarded-generation readiness.
- `run_summary.xlsx`: scheduling summary, validation checks, run metadata, unscheduled reasons, resource audit and residual analysis.
- `template2_submission_validation.xlsx`: Template 2 field validation, source-to-output reconciliation, programme schedule coverage and readiness status.
- `timetable_visualisation_validation.xlsx`: reconciliation checks confirming that visual workbooks contain expected scheduled entries with no missing entries, unexpected entries or invalid overlaps.
- `exception_resolution_and_upload_approval.xlsx`: unified staff queue for input quarantines, search failures and unclear remarks, with separate saved-output and full-cluster upload gates.

Visual export validation and Template 2 structural readiness pass. Operational upload approval remains separately gated and must not be inferred from workbook-format readiness alone.

## Current Completeness-Gate Metrics

```text
Total teaching occurrences: 3670
Schedulable occurrences: 3356
Quarantined input occurrences: 314
Scheduled occurrences: 3267
Scheduler search failures: 89
Scheduled hard-constraint violations: 0
Coverage of schedulable demand: 3267 / 3356 = 97.35%
Coverage of total recorded demand: 3267 / 3670 = 89.02%
```

The `89.02%` total-recorded-demand coverage includes quarantined source records. The primary scheduling-performance measure is `97.35%` coverage of schedulable demand.

## Template 2 Metrics

```text
Proposed timetable rows: 3065
All-valid scheduled Template 2 rows: 3039
Submission-ready Template 2 rows: 195
Template 2 invalid rows: 0
Qualifying submission-ready programme-years: 20
Minimum required programme-year schedules: 20
Template 2 readiness: PASS
```

## Known Limitations

- The scheduler is heuristic and does not prove global optimality.
- Quarantined records require source-data correction or stakeholder clarification.
- Scheduler search failures remain visible for manual review.
- Current upload approval is intentionally blocked until relevant source corrections and special-request confirmations are verified by a fresh run.
- The prototype supports timetabling staff and does not replace staff judgement or final approval.
