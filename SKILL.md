---
name: xlsx-sheet-splitter
description: >-
  Use this skill whenever the user needs to split, export, extract, or separate
  worksheets from a .xlsx workbook into individual .xlsx files. Trigger for
  English or Chinese-language requests about exporting every Sheet, worksheet,
  tab, or subtable as its own workbook. This skill is specialized for preserving
  worksheet data exactly; do not summarize, clean, reformat, rename columns,
  recalculate, or otherwise transform cell data unless the user explicitly asks
  for that separately.
---

# XLSX Sheet Splitter

Use this skill to split one `.xlsx` workbook into one `.xlsx` file per worksheet while preserving the worksheet's cell data. The key success criterion is data fidelity: every exported workbook must contain the same worksheet data as the corresponding source worksheet, with no changed, missing, or invented cell values.

## When To Use

Use this skill when the user asks to:

- Upload or provide an `.xlsx` file and check whether it contains worksheets/sheets/subtables.
- Export `Sheet1`, `Sheet2`, `Sheet3`, etc. into separate spreadsheet files.
- Split one workbook into multiple workbooks, one per worksheet.
- Preserve the original worksheet data exactly while splitting.

Do not use this skill for general spreadsheet analysis, charting, cleaning, formula design, report generation, or CSV conversion unless the user also specifically wants worksheet splitting.

## Required Workflow

1. Confirm the input is an `.xlsx` workbook. If the user provides `.xls`, `.xlsm`, `.csv`, or another format, ask before converting or proceeding.
2. Treat every worksheet as data-bearing, including sheets that appear empty or are hidden. Export all worksheets unless the user explicitly asks for a subset.
3. Do not use pandas for the split. Pandas can change types, formulas, formatting, empty rows/columns, dates, and leading zeros. Use the bundled `scripts/split_workbook.py` script instead.
4. Save exports in a new output directory named after the input workbook, for example `input_sheet_exports/`.
5. Keep the original workbook untouched.
6. After exporting, verify each output workbook against the source worksheet using the script's validation result. If any mismatch is reported, stop and fix the issue before telling the user the task is complete.
7. Return a concise summary: source file, worksheet count, output directory, exported filenames, and validation status.

## Bundled Script

Run the splitter from this skill directory:

```bash
python scripts/split_workbook.py "path/to/input.xlsx" --output-dir "path/to/output_dir"
```

If `openpyxl` is missing, install it with:

```bash
python -m pip install openpyxl
```

The script creates:

- One `.xlsx` file per worksheet.
- `split_manifest.json`, containing worksheet names, output filenames, dimensions, non-empty cell counts, and validation results.

## Data Fidelity Rules

- Preserve formulas as formulas by default. A formula cell in the source should remain the same formula string in the exported worksheet.
- Preserve static values exactly, including strings, numbers, booleans, dates, blanks, errors, and leading zeros stored as text.
- Preserve worksheet names inside the exported files.
- Preserve merged cell ranges and basic workbook metadata where possible.
- Do not rename headers, trim whitespace, infer data types, sort rows, remove blank rows, delete blank columns, or normalize text.
- Do not claim success unless validation passes for every worksheet.

## Formula Caveat

When a formula references another worksheet, splitting that sheet into its own workbook preserves the formula text but may leave the reference unresolved because the referenced sheet is no longer present. Do not silently replace formulas with values. If cross-sheet formulas are detected or suspected, tell the user and ask whether they want:

- Formula-preserving exports, where formulas remain unchanged but may reference missing sheets.
- Value-only exports, where visible cached formula results are exported instead of formulas.

The default is formula-preserving because it best preserves the original worksheet cell content.

## Completion Checklist

Before final response, check:

- The number of exported `.xlsx` files equals the number of worksheets in the source workbook.
- Every worksheet listed in the source appears in `split_manifest.json`.
- Each export's validation status is `passed`.
- No mismatch count is greater than zero.
- The original workbook was not modified.

If any check fails, report the failure and do not present the exports as complete.

## Example Response

```text
Split complete: the source file contains 3 worksheets and 3 new workbooks were exported to output_dir.

- Sheet1 -> source__Sheet1.xlsx, validation passed
- Sheet2 -> source__Sheet2.xlsx, validation passed
- Sheet3 -> source__Sheet3.xlsx, validation passed

Validation shows that each exported workbook matches the corresponding source worksheet data.
```
