# AGENTS.md - Engineering Timetable Scheduler

## Project Scope

This repository contains the DSC2204 Integrative Team Project prototype for SIT Engineering Cluster timetabling. The final deliverable is the full Engineering scope, including DSC. DSC-only mode is a regression and demonstration aid, not the final project result.

The system accepts consolidated scheduling requirements, validates and quarantines unsafe records, anchors authoritative fixed sessions, schedules non-fixed demand around them, checks hard and soft constraints, and exports official Template 2 and review workbooks.

## Current Validated Release

The current isolated Engineering run is `20260716_135553_7aca0f`.

- Automated tests: `385 passed`
- Known openpyxl data-validation warnings: `84`
- Final release validation: `PASS`
- Recorded teaching occurrences: `3670`
- Schedulable occurrences: `3356`
- Quarantined input occurrences: `314`
- Scheduled occurrences: `3267`
- Scheduler search failures: `89`
- Coverage of schedulable demand: `97.35%`
- Coverage of total recorded demand: `89.02%`
- Scheduled hard-constraint violations: `0`
- Proposed timetable rows: `3065`
- All-valid Template 2 rows: `3039`
- Strict submission-ready Template 2 rows: `195`
- Qualifying submission-ready programme-years: `20`
- Minimum required programme-years: `20`
- Template 2 readiness: `PASS`
- Fixed-session integrity: `PASS`
- Visual validation: `PASS`
- DSC inclusion: `PASS`

The `97.35%` figure is the scheduling-performance metric because its denominator contains only schedulable demand. The `89.02%` figure includes quarantined source records and is an input-readiness measure, not the algorithm success rate.

The earlier `2777 / 2747 / 30 / 98.92%` v1.0 figures and the later `3562 / 3214` figures are historical development evidence only. Do not use them as the current release result.

## Authoritative Data

- The single bundled dataset is under the repository-root `Data/` folder.
- `Data/Requirements_ENG/` contains the Engineering programme workbooks, including DSC.
- `Data/Requirements Template.xlsx` is the consolidated scheduling input example.
- `Data/Upload template_System (Template 2).xlsx` is the official output template.
- `Data/Requirements_ENG/Requirements Template_Lab (ENG) - AY25 Tri 1.xlsx` is the authoritative fixed-session source.
- Common modules, venue information, timetable constraints and university-wide modules remain in `Data/`.
- Do not restore the removed `timetable_scheduler/input/` legacy mirror.
- Do not edit raw institutional input files silently.

## Scheduling Safety

- Hard constraints must never be weakened.
- Scheduled assignments must have zero hard violations.
- Unsafe or unresolved demand must remain quarantined or unscheduled and visible in reports.
- Do not count quarantined or unscheduled occurrences as scheduled.
- Do not increase coverage by changing the demand denominator.
- Do not add randomness or replace the scheduler with OR-Tools.
- The optimiser must not move authoritative fixed assignments or accept hard violations.

Hard rules include room, tutor and student-group clash prevention; room capacity; delivery-mode compatibility; odd/even teaching patterns; academic-calendar restrictions; and configured operating-hour restrictions. Use `config.py` and the existing constraint checker as the implementation source of truth.

## Fixed And Common Sessions

- Valid official fixed sessions are anchored exactly as supplied.
- Non-fixed demand is scheduled around accepted fixed reservations.
- Conflicting or incomplete fixed source rows are quarantined for review, not moved or guessed.
- Current fixed evidence is `834` official occurrences, `595` anchored and `239` fixed occurrences quarantined.
- The `239` fixed quarantine count is a subset of the overall `314` quarantined occurrences; do not conflate them.
- Common-module grouping must follow the supplied module, year and participating-programme mapping.
- Shared enrolment must count each participating cohort once.
- Unsupported or ambiguous multi-code mappings remain quarantined with their original reasons.

## Input Validation

- Workbook roles are detected by structure and headers, not filenames.
- Global structural errors block generation.
- Safely isolated row-level errors may quarantine only affected requirements.
- Preflight and guarded-generation reports must preserve source file, row, issue and disposition traceability.
- Public holidays and term breaks must use configured authoritative calendar evidence.

## Output Rules

- Preserve the official 16-sheet Template 2 structure and column names.
- Template 2 `Room1` must use `assignment.room.room_id`.
- `Template2_Submission_Ready.xlsx` contains only valid rows from complete programme-years.
- `Template2_With_Visuals.xlsx` is a separate companion workbook; its first 16 sheets must remain the official Template 2 sheets.
- Programme, tutor and room visuals are derived from validated scheduled assignments and must not reschedule data.
- Unscheduled and quarantined demand remains in exception and validation reports.

## Exception Resolution And Upload Approval

- Every Engineering run must export `exception_resolution_and_upload_approval.xlsx`.
- The workbook must preserve source-row evidence for input quarantines, scheduler search failures and special requests requiring review.
- Staff-entered resolution fields are an audit record; changing a status must not directly alter scheduled assignments or Template 2 rows.
- Approved corrections must be applied to the authoritative consolidated or fixed-session source and verified by a fresh scheduler run.
- Generated repair proposals are pending suggestions only. They may be applied on a fresh run only when staff mark them `ACCEPTED`, provide an approver, and select the prior resolution workbook as the optional approved-repair input.
- Accepted repairs must match the original proposal exactly, may move only non-fixed assignments, and must pass full hard-constraint revalidation; stale, edited or unsafe proposals are rejected and audited.
- The strict saved-output gate and the full Engineering-completion gate are separate decisions.
- A Template 2 validation `PASS` does not override open critical remarks for programme-years included in that saved workbook.
- Full Engineering upload approval requires zero quarantined occurrences, zero scheduler search-failure occurrences, zero open special-request reviews, complete programme-years and zero scheduled hard violations.
- Hard constraints cannot be waived through an `APPROVED_NON_HARD_EXCEPTION` resolution status.

Preserve these evidence outputs:

- `preflight_report.xlsx`
- `run_summary.xlsx`
- `guarded_generation_report.xlsx`
- `template2_submission_validation.xlsx`
- `template2_programme_year_reconciliation.xlsx`
- `template2_exclusion_audit.xlsx`
- `fixed_session_integrity_validation.xlsx`
- `timetable_visualisation_validation.xlsx`
- `run_manifest.xlsx`
- `exception_resolution_and_upload_approval.xlsx`

## Coding Rules

- Read existing code before editing.
- Use Python type hints and short docstrings.
- Keep functions small and changes scoped.
- Reuse `Course`, `Room`, `TimeSlot` and `Assignment` from `data/models.py`.
- Do not redefine dataclasses.
- Use constants from `config.py` where applicable.
- Keep deterministic behaviour and add focused tests.
- Do not change scheduler or optimiser behaviour during report and release cleanup.

## Documentation And AI Use

- Keep assessment discussion, presentation material and AI-use disclosure in the submitted report, not as standalone repository or release-package files.
- Repository documentation should be limited to prototype operation, verified results and developer guidance.
- Do not invent or manually adjust verified metrics.
- The report, slides, poster and demo material must use the same current validation record.

## Commands

Run tests from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run the final Engineering workflow from `timetable_scheduler/`:

```powershell
..\.venv\Scripts\python.exe main.py --scope eng --skip-optimisation --max-candidate-patterns 300 --max-retry-assignments 50 --skip-unscheduled-diagnostics --progress-interval 25 --audit-demand-metrics
```

Run release validation from the repository root:

```powershell
.\.venv\Scripts\python.exe validate_release.py --current-outputs
```

Build the clean source package:

```powershell
.\.venv\Scripts\python.exe scripts\build_clean_release.py
```

## Repository Hygiene

- Generated outputs remain under `timetable_scheduler/generated/`, `timetable_scheduler/output_files/`, `dist/` and `final_verification/` and are ignored by Git.
- Do not commit virtual environments, caches, temporary files, generated workbooks or release archives.
- Do not delete required files under `Data/`.
- Do not merge to `main`, create tags or delete branches unless the user explicitly requests it.
- Review `git status`, tests and release validation before every commit.

## Current Freeze

Core scheduling and optimisation behaviour is frozen. Scenario comparison, solver replacement and unrelated innovation remain out of scope. Only evidence-backed validation, documentation, packaging, UI reliability and release-hygiene changes are permitted.
