# Presentation Evidence

## Core Evidence Slide

Use these as the current scheduling-safety headline figures:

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

Speaking note:

```text
The scheduler placed 97.35% of schedulable teaching demand while keeping scheduled hard-constraint violations at zero. The lower 89.02% total-recorded-demand figure includes source records quarantined for staff review, so it is not the algorithm success rate.
```

## Template 2 Readiness Slide

```text
Proposed timetable rows: 3065
All-valid scheduled Template 2 rows: 3039
Submission-ready Template 2 rows: 195
Template 2 invalid rows: 0
Qualifying submission-ready programme-years: 20
Minimum required programme-year schedules: 20
Template 2 readiness: PASS
```

Key framing:

- The proposed timetable contains valid scheduled rows for review.
- The submission-ready workbook is stricter and excludes incomplete or unresolved programme-years.
- Unresolved demand remains visible in reports rather than being hidden in Template 2.
- The saved workbook meets the assessed structural minimum because `20` qualifying programme-years meets the required `20`.
- Operational upload approval remains a separate decision and is blocked while critical special requests in the saved scope remain open.

## Resolution And Upload-Control Slide

Show `exception_resolution_and_upload_approval.xlsx` and explain:

- `Resolution Queue` combines quarantines, search failures and unclear remarks with source-row traceability.
- Staff record ownership, approved corrections and rerun evidence without editing generated timetable rows.
- `Upload Approval` separates the strict saved-output gate from the full Engineering-cluster gate.
- Hard constraints cannot be waived by an approval status.

Use this line:

```text
Template 2 format readiness tells us the workbook is structurally valid; the operational gate tells staff whether unresolved evidence still blocks internal-system handoff.
```

## Visual Timetable Workbooks

The prototype creates three operational visual workbooks after a successful Engineering run:

- `Programme_Timetable_Visuals.xlsx`
- `Tutor_Timetable_Visuals.xlsx`
- `Room_Timetable_Visuals.xlsx`
- `Template2_With_Visuals.xlsx`

Presentation framing:

```text
The timetable is generated once, validated for hard constraints, and then exported into multiple review formats. The visual workbooks make the validated schedule easier to read; they do not change the timetable.
```

## Final Visual Counts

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

## Human-Control Message

Use this line in the presentation:

```text
The system supports timetabling staff by automating repetitive placement, checking, formatting and reporting work while leaving exceptions and final approval under staff control.
```

Avoid claims that the prototype replaces staff, proves global mathematical optimality or reduces workload by a specific measured percentage.
