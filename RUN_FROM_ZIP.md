# Run the Scheduler from the ZIP

This package contains the scheduler source code, Engineering datasets, input
example, official Template 2 workbook and launch scripts. It does not bundle
Python or a virtual environment.

## Before You Start

You need:

- Windows 10 or Windows 11
- Python 3.11 or newer, with `py` available in PowerShell
- Internet access for the first dependency installation
- Microsoft Excel or another `.xlsx` viewer to inspect generated workbooks

When installing Python from [python.org](https://www.python.org/downloads/windows/),
select **Add Python to PATH**.

## 1. Extract the ZIP

Right-click `itp_group5_prototype_v1.1.0.zip`, select **Extract All**, and open
the extracted folder. Do not run the scheduler from inside the ZIP preview.

For example, extract it to:

```text
C:\TimetableScheduler
```

## 2. Open PowerShell in the Extracted Folder

In File Explorer, open the extracted folder, click the address bar, type
`powershell`, and press Enter.

Check that Python is available:

```powershell
py --version
```

## 3. Create the Local Python Environment

Run these commands from the extracted folder:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The dependency installation is required only once for that extracted copy.
You do not need to activate the virtual environment because the commands use
its Python executable directly.

## 4. Launch the Desktop Scheduler

```powershell
cd timetable_scheduler
..\.venv\Scripts\python.exe run_ui.py
```

The **Engineering Timetable Scheduler** window should open.

## 5. Generate a Timetable

1. Select the consolidated scheduling workbook. For a bundled example, use
   `Data\Requirements Template.xlsx` from the extracted folder.
2. Review the input validation result. Problem rows are held for review rather
   than forced into the timetable.
3. Generate the Engineering timetable.
4. Review the proposed timetable, Template 2 output, visual timetables and
   exception reports.
5. Open **Resolve Exceptions & Check Upload**. Correct source-data issues in
   the authoritative workbook; pending scheduling repairs may be accepted only
   after staff review and entry of an approver.
6. To apply accepted repairs, start a fresh run and select the saved resolution
   workbook under **Approved Repairs (Optional)**. Edited, stale or hard-unsafe
   proposals are rejected and recorded in **Repair Application Audit**.
7. Review the new evidence before approving anything for upload.

The strict Template 2 output is written to:

```text
timetable_scheduler\output_files\Template2_Submission_Ready.xlsx
```

The workbook contains complete programme-year schedules in the official
Template 2 structure. It is one workbook, not one file per programme-year.

## Optional: Run the Controlled Demo

Return to the extracted folder and run:

```powershell
cd ..
.\scripts\run_demo.ps1
```

If PowerShell blocks local scripts, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_demo.ps1
```

## Optional: Run the Tests

From the extracted folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result:

```text
385 passed
```

Known openpyxl data-validation warnings do not indicate test failures.

## Common Problems

### `py` is not recognised

Install Python, select **Add Python to PATH**, close PowerShell, and open it
again.

### A package cannot be downloaded

Check the internet connection and rerun:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### The desktop window does not open

Make sure the command is run from the `timetable_scheduler` folder and uses
the virtual-environment Python shown above.

### An Excel output cannot be replaced

Close the workbook in Excel before generating again. Excel may lock files that
are currently open.

### Some classes are not scheduled

This is intentional when no safe placement exists. Review the generated
exception, preflight and run-summary workbooks, correct the authoritative input,
and rerun. Do not manually treat an unresolved class as safely scheduled.

