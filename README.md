# Engineering Timetable Scheduler

A local Python prototype that converts consolidated SIT Engineering Cluster requirements into a hard-constraint-safe proposed timetable, including DSC. It validates source data, anchors official fixed sessions, schedules flexible demand around them, and exports Template 2, visual timetables and review evidence.

| Release check | Result |
| --- | ---: |
| Automated tests | `385 passed` |
| Scheduled hard violations | `0` |
| Schedulable-demand coverage | `97.35%` |
| Template 2 readiness | `PASS` |
| Qualifying programme-years | `20 / 20` |
| Fixed-session integrity | `PASS` |
| Visual validation | `PASS` |
| DSC inclusion | `PASS` |

## Workflow

```mermaid
flowchart LR
    A["Consolidated Schedule"] --> B["Input validation"]
    B --> C["Fixed-session anchoring"]
    C --> D["Safe schedule generation"]
    D --> E["Hard and soft checks"]
    E --> F["Template 2 and visual outputs"]
    F --> I["Resolution queue, repair review and upload gate"]
    B --> G["Quarantine and review reports"]
    D --> H["Unscheduled reasons"]
```

The scheduler never improves coverage by accepting a hard violation. Invalid, ambiguous or unplaceable demand remains visible for staff review.

## Capabilities

- Detects workbook roles from worksheet structure and headers.
- Runs upload-boundary preflight validation with source-row traceability.
- Separates official fixed sessions from non-fixed teaching demand.
- Preserves room, tutor, student-group, capacity, mode, week-pattern and calendar constraints.
- Consolidates supported common modules across participating cohorts.
- Interprets supported scheduling remarks deterministically and reports ambiguous requests.
- Supports bounded soft-constraint optimisation when runtime permits.
- Exports official Template 2, a separate visual companion and stakeholder review workbooks.
- Keeps quarantined and unscheduled demand explicit rather than hiding it.
- Combines input quarantines, search failures and unclear special requests into one controlled resolution queue.
- Suggests bounded, deterministic repairs for selected scheduler search failures without moving fixed sessions.
- Applies a proposal only on a fresh run after staff acceptance, named approval and full hard-constraint revalidation.
- Separates validated partial-output approval from full Engineering-cluster upload approval.

## Quick Start

If you received the release ZIP, start with [`RUN_FROM_ZIP.md`](RUN_FROM_ZIP.md).

Run from Windows PowerShell at the repository root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Launch the desktop application:

```powershell
cd timetable_scheduler
..\.venv\Scripts\python.exe run_ui.py
```

In the application:

1. Select the **Consolidated Schedule**.
2. Validate the input and review any warnings.
3. Generate the timetable.
4. Open the proposed, submission-ready and visual outputs.
5. Open **Resolve Exceptions & Check Upload** and review unresolved items and pending repair proposals.
6. For a scheduling repair, mark only an unchanged proposal `ACCEPTED`, enter **Approved By**, then select that workbook under **Approved Repairs (Optional)** for a fresh run.
7. Correct source-data issues in the authoritative workbook, rerun, and upload only when the relevant gate passes.

Editing a proposal does not directly alter a timetable. Changed, stale, unauthorised or hard-unsafe proposals are rejected and recorded in **Repair Application Audit**.

## Engineering Validation Run

For the reproducible non-optimised Engineering run:

```powershell
cd timetable_scheduler
..\.venv\Scripts\python.exe main.py --scope eng --skip-optimisation --max-candidate-patterns 300 --max-retry-assignments 50 --skip-unscheduled-diagnostics --progress-interval 25 --audit-demand-metrics
```

The bounded command is intended for validation and demonstration. Skipping optimisation keeps runtime predictable without changing hard-constraint safety.

## Input Data

The single authoritative bundled dataset is under [`Data/`](Data/):

| Input | Purpose |
| --- | --- |
| `Requirements Template.xlsx` | Consolidated schedule input example using Template 1 structure |
| `Requirements_ENG/` | Full Engineering programme requirements, including DSC |
| `Requirements Template_Lab (ENG) - AY25 Tri 1.xlsx` | Official fixed sessions |
| `Common Modules(Sheet1).csv` | Shared-module mapping |
| `Venue Information(Campus Court).csv` | Room identifiers and capacities |
| `TTConstraints_timetline(Constraints).xlsx` | Timetabling constraints |
| `Uni-Wide Module.xlsx` | University-wide module information |
| `Upload template_System (Template 2).xlsx` | Official output workbook template |

Raw institutional workbooks are not modified by the scheduler. The removed `timetable_scheduler/input/` folder was a byte-identical legacy mirror and is no longer required.

## Generated Outputs

Generated files are written to `timetable_scheduler/output_files/` and `timetable_scheduler/generated/`. Both folders are intentionally ignored by Git.

| Output | Purpose |
| --- | --- |
| `final_timetable_engineering_cluster.xlsx` | Full proposed Engineering timetable |
| `Template2_Submission_Ready.xlsx` | Strict official Template 2 output for complete programme-years |
| `Template2_With_Visuals.xlsx` | Separate Template 2 companion with programme calendar views |
| `Template2_All_Valid_Scheduled_Rows.xlsx` | All valid scheduled rows for review |
| `Programme_Timetable_Visuals.xlsx` | Programme-year timetable views |
| `Tutor_Timetable_Visuals.xlsx` | Tutor timetable views |
| `Room_Timetable_Visuals.xlsx` | Room timetable views |
| `run_summary.xlsx` | Metrics, validation checks and unscheduled reasons |
| `guarded_generation_report.xlsx` | Schedulable and quarantined demand reconciliation |
| `preflight_report.xlsx` | Input issues and recommendations |
| `exception_resolution_and_upload_approval.xlsx` | Staff resolution queue, repair proposals, application audit and upload checks |
| `template2_submission_validation.xlsx` | Template 2 completeness and validity evidence |
| `timetable_visualisation_validation.xlsx` | Visual-output reconciliation evidence |

The official submission workbook retains its required 16-sheet structure. Visual sheets are placed only in the separate companion workbook. Template 2 `Room1` continues to use the assigned room ID.

## Verified Result

Latest isolated Engineering run: `20260716_135553_7aca0f`

### Scheduling

| Metric | Result |
| --- | ---: |
| Recorded teaching occurrences | `3,670` |
| Schedulable occurrences | `3,356` |
| Quarantined input occurrences | `314` |
| Scheduled occurrences | `3,267` |
| Scheduler search failures | `89` |
| Scheduled hard violations | `0` |
| Coverage of schedulable demand | `97.35%` |
| Coverage of total recorded demand | `89.02%` |

`97.35%` is the scheduling-performance measure because it uses schedulable demand as the denominator. `89.02%` includes quarantined source records and should be read as an input-readiness measure.

### Template 2 And Visuals

| Metric | Result |
| --- | ---: |
| Proposed timetable rows | `3,065` |
| All-valid Template 2 rows | `3,039` |
| Strict submission-ready rows | `195` |
| Invalid Template 2 rows | `0` |
| Qualifying programme-years | `20` |
| Programme visual sheets | `98` |
| Tutor visual sheets | `239` |
| Room visual sheets | `48` |
| Missing or unexpected visual entries | `0` |

Earlier v1.0 and intermediate validation figures remain historical development evidence only. Current assessed-report claims should use the result above.

## Tests And Release Validation

Run the complete suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result: `385 passed`. The 84 known openpyxl warnings concern unsupported Excel data-validation extensions and do not represent test failures.

After generating the Engineering evidence, run:

```powershell
.\.venv\Scripts\python.exe validate_release.py --current-outputs
```

Expected result: `FINAL RELEASE VALIDATION: PASS`.

Build a clean source package with:

```powershell
.\.venv\Scripts\python.exe scripts\build_clean_release.py
```

The package contains runtime code, authoritative input data, setup/demo guidance, automated tests and release-validation entry points. It excludes Git history, environments, caches, generated workbooks, report/presentation assets and legacy input mirrors.

## Repository Layout

```text
Data/                         Authoritative project inputs
scripts/                      Demo, metrics, validation and packaging tools
timetable_scheduler/
  data/                       Loaders and dataclasses
  engine/                     Constraints, validation and diagnostics
  generator/                  Fixed and flexible schedule generation
  optimiser/                  Bounded local search
  output/                     Template 2, reports and visual exports
  ui/                         Desktop application
  tests/                      Automated test suite
```

## Limitations

- The scheduler is heuristic and does not prove global mathematical optimality.
- Quarantined records require corrected source data or stakeholder clarification.
- Search failures may require additional search time, resource changes or manual review.
- The resolution workbook is a human-review boundary: approved source corrections and accepted repair proposals require a fresh run, and every repair is revalidated before application.
- Direct integration with the institutional scheduling system is not implemented; the controlled handoff remains the validated Template 2 workbook.
- The prototype supports timetabling staff; it does not replace final human approval.
- No exact staff time-saving percentage is claimed because no formal timing study was performed.

## Project Evidence

- [Final results](FINAL_RESULTS.md)
- [Demo and local operation](DEMO.md)

Assessment discussion, presentation material and AI-use disclosure are maintained in the submitted report rather than duplicated as repository artifacts.
