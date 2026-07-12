# Demo Script

## Opening

```text
This prototype supports SIT Engineering timetabling staff by converting consolidated scheduling requirements into a proposed timetable, validating hard constraints, separating unresolved records, and exporting review workbooks.
```

Do not describe the prototype as replacing timetabling staff. Staff remain responsible for exception review and final approval.

## Run Command

```powershell
cd C:\Users\Admin\Documents\GitHub\itp_group5\timetable_scheduler
..\.venv\Scripts\python.exe main.py --scope eng --skip-optimisation --max-candidate-patterns 300 --max-retry-assignments 50 --skip-unscheduled-diagnostics --progress-interval 25 --audit-demand-metrics
```

## Evidence To Point Out

After the run completes, show:

1. `generated/guarded_generation_report.xlsx`
2. `generated/run_summary.xlsx`
3. `generated/template2_submission_validation.xlsx`
4. `generated/timetable_visualisation_validation.xlsx`
5. `generated/exception_resolution_and_upload_approval.xlsx`
6. `output_files/Template2_Submission_Ready.xlsx`
7. `output_files/Template2_With_Visuals.xlsx`
8. `output_files/Programme_Timetable_Visuals.xlsx`
9. `output_files/Tutor_Timetable_Visuals.xlsx`
10. `output_files/Room_Timetable_Visuals.xlsx`

## Suggested Narration

```text
The current run contains 3670 recorded teaching occurrences. Of these, 3356 are schedulable after input validation and 314 are quarantined for staff review. The scheduler places 3267 schedulable occurrences, leaving 89 search failures visible rather than forcing invalid allocations.
```

```text
The main safety result is that scheduled hard-constraint violations remain zero. The scheduling-performance coverage is 3267 out of 3356 schedulable occurrences, or 97.35%.
```

```text
The lower 89.02% total-recorded-demand figure includes quarantined source records. We report it for transparency, but it is not the algorithm success rate.
```

## Template 2 Segment

Point out:

- proposed timetable rows: `3065`;
- all-valid scheduled Template 2 rows: `3039`;
- submission-ready Template 2 rows: `195`;
- invalid Template 2 rows: `0`;
- qualifying submission-ready programme-years: `20`;
- minimum required programme-year schedules: `20`;
- Template 2 readiness: `PASS`.

Suggested narration:

```text
The submission-ready Template 2 workbook is stricter than the proposed timetable. Twenty programme-years qualify against the required twenty and the workbook validation passes. A separate operational upload gate still blocks handoff while critical special requests in the saved scope remain unconfirmed.
```

## Resolution And Approval Segment

Open `exception_resolution_and_upload_approval.xlsx` and show:

1. `Overview`
2. `Resolution Queue`
3. `Upload Approval`

Suggested narration:

```text
The scheduler does not treat a technically valid workbook as automatic permission to upload. This queue assigns unresolved source, search and remarks issues to staff, records approved corrections, and requires a fresh verified run. Hard constraints cannot be waived through this workflow.
```

## Visual Timetable Segment

Open the visual workbooks:

1. `Programme_Timetable_Visuals.xlsx`
2. `Tutor_Timetable_Visuals.xlsx`
3. `Room_Timetable_Visuals.xlsx`

Suggested narration:

```text
The visual workbooks are generated from the validated scheduled assignments. They do not run a second scheduler and they do not change Template 2. They simply make the same timetable easier to inspect by programme-year, tutor and room.
```

Point out:

- incomplete programme-years have warning banners;
- fixed sessions use a stronger border;
- online and external sessions have distinct labels;
- every block contains a traceable assignment ID;
- validation reports `Visual export status: PASS`;
- missing visual entries, unexpected entries and invalid overlaps are all `0`.

## Closing

```text
The prototype reduces manual placement, checking, formatting and reporting effort while keeping exceptional decisions and final internal-system approval under staff control.
```
