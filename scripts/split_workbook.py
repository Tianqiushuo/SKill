from __future__ import annotations

import argparse
import json
import re
import sys
from copy import copy, deepcopy
from pathlib import Path
from typing import Any

try:
    from openpyxl import Workbook, load_workbook
except ImportError as exc:  # pragma: no cover - helpful CLI failure path
    raise SystemExit(
        "Missing dependency: openpyxl. Install it with `python -m pip install openpyxl`."
    ) from exc


INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename_part(value: str, max_length: int = 80) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", value).strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned or "sheet")[:max_length]


def unique_output_path(output_dir: Path, stem: str, sheet_name: str) -> Path:
    base = f"{safe_filename_part(stem)}__{safe_filename_part(sheet_name)}"
    candidate = output_dir / f"{base}.xlsx"
    counter = 2
    while candidate.exists():
        candidate = output_dir / f"{base}_{counter}.xlsx"
        counter += 1
    return candidate



def copy_cells(src_ws: Any, dst_ws: Any) -> None:
    """Copy cell values and styles from source to destination worksheet.

    Critical: we must NOT copy ``_style`` (a style-table index) directly,
    because each Workbook has its own style table.  Copying the index from
    one workbook into another points to the wrong style (or out of range),
    producing garbled/corrupted output files.

    Instead, copy each cell's individual style properties (font, fill, border,
    alignment, number_format, protection) which openpyxl will register in the
    destination workbook's own style table on save.
    """
    for row in src_ws.iter_rows():
        for src_cell in row:
            dst_cell = dst_ws[src_cell.coordinate]
            dst_cell.value = src_cell.value

            if src_cell.has_style:
                dst_cell.font = copy(src_cell.font)
                dst_cell.fill = copy(src_cell.fill)
                dst_cell.border = copy(src_cell.border)
                dst_cell.alignment = copy(src_cell.alignment)
                dst_cell.number_format = src_cell.number_format
                dst_cell.protection = copy(src_cell.protection)

            if src_cell.hyperlink:
                dst_cell._hyperlink = copy(src_cell.hyperlink)
            if src_cell.comment:
                dst_cell.comment = copy(src_cell.comment)


def copy_dimensions(src_ws: Any, dst_ws: Any) -> None:
    """Copy column and row dimensions to the destination worksheet.

    We use ``deepcopy`` to avoid sharing internal references (notably
    ``dimension.parent``) with the source worksheet.  Shallow copying
    leaves ``parent`` pointing at the source, which can corrupt the XML
    when the destination workbook is saved.

    The ``_style`` array (which drives the computed ``style_id`` property)
    is reset to ``None`` because the destination workbook has its own style
    table.  Individual style attributes (font, fill, border, alignment,
    number_format, protection) are deepcopied and will be registered in the
    destination's style table automatically when the workbook is saved.
    """
    for key, dimension in src_ws.column_dimensions.items():
        dst_ws.column_dimensions[key] = deepcopy(dimension)
        dst_ws.column_dimensions[key].worksheet = dst_ws
        dst_ws.column_dimensions[key]._style = None

    for key, dimension in src_ws.row_dimensions.items():
        dst_ws.row_dimensions[key] = deepcopy(dimension)
        dst_ws.row_dimensions[key].worksheet = dst_ws
        dst_ws.row_dimensions[key]._style = None


def copy_worksheet(src_ws: Any, dst_ws: Any, warnings: list[str]) -> None:
    dst_ws.title = src_ws.title
    dst_ws.sheet_format = deepcopy(src_ws.sheet_format)
    dst_ws.sheet_properties = deepcopy(src_ws.sheet_properties)
    dst_ws.freeze_panes = src_ws.freeze_panes

    copy_cells(src_ws, dst_ws)
    copy_dimensions(src_ws, dst_ws)

    for merged_range in src_ws.merged_cells.ranges:
        dst_ws.merge_cells(str(merged_range))

    for attr in (
        "page_margins",
        "page_setup",
        "print_options",
        "auto_filter",
        "data_validations",
        "conditional_formatting",
    ):
        try:
            setattr(dst_ws, attr, deepcopy(getattr(src_ws, attr)))
        except Exception as exc:  # noqa: BLE001 - non-data workbook metadata is best effort
            warnings.append(f"Could not copy worksheet attribute {attr}: {exc}")

    for table in src_ws.tables.values():
        try:
            dst_ws.add_table(deepcopy(table))
        except Exception as exc:  # noqa: BLE001 - tables are metadata; cell data is validated
            warnings.append(f"Could not copy table {table.name}: {exc}")

    if getattr(src_ws, "_charts", None):
        warnings.append("Charts are not copied; worksheet cell data is still validated.")
    if getattr(src_ws, "_images", None):
        warnings.append("Images are not copied; worksheet cell data is still validated.")


def comparable_cell_value(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    return value


def count_non_empty_cells(ws: Any) -> int:
    total = 0
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                total += 1
    return total


def validate_export(source_ws: Any, exported_ws: Any, max_mismatches: int = 50) -> dict[str, Any]:
    mismatches: list[dict[str, Any]] = []

    if source_ws.max_row != exported_ws.max_row:
        mismatches.append(
            {
                "cell": "<worksheet>",
                "source": f"max_row={source_ws.max_row}",
                "exported": f"max_row={exported_ws.max_row}",
            }
        )
    if source_ws.max_column != exported_ws.max_column:
        mismatches.append(
            {
                "cell": "<worksheet>",
                "source": f"max_column={source_ws.max_column}",
                "exported": f"max_column={exported_ws.max_column}",
            }
        )

    max_row = max(source_ws.max_row, exported_ws.max_row)
    max_column = max(source_ws.max_column, exported_ws.max_column)

    compared_cells = 0
    for row in range(1, max_row + 1):
        for column in range(1, max_column + 1):
            source_cell = source_ws.cell(row=row, column=column)
            exported_cell = exported_ws.cell(row=row, column=column)
            compared_cells += 1

            source_value = comparable_cell_value(source_cell.value)
            exported_value = comparable_cell_value(exported_cell.value)
            if source_value != exported_value or source_cell.data_type != exported_cell.data_type:
                mismatches.append(
                    {
                        "cell": source_cell.coordinate,
                        "source": source_value,
                        "exported": exported_value,
                        "source_type": source_cell.data_type,
                        "exported_type": exported_cell.data_type,
                    }
                )
                if len(mismatches) >= max_mismatches:
                    break
        if len(mismatches) >= max_mismatches:
            break

    source_merged = sorted(str(item) for item in source_ws.merged_cells.ranges)
    exported_merged = sorted(str(item) for item in exported_ws.merged_cells.ranges)
    if source_merged != exported_merged:
        mismatches.append(
            {
                "cell": "<merged_ranges>",
                "source": source_merged,
                "exported": exported_merged,
            }
        )

    return {
        "status": "passed" if not mismatches else "failed",
        "compared_cells": compared_cells,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def split_workbook(input_file: Path, output_dir: Path) -> dict[str, Any]:
    if input_file.suffix.lower() != ".xlsx":
        raise ValueError(f"Expected a .xlsx file, got: {input_file}")
    if not input_file.exists():
        raise FileNotFoundError(input_file)

    output_dir.mkdir(parents=True, exist_ok=True)

    source_wb = load_workbook(input_file, data_only=False)
    manifest: dict[str, Any] = {
        "input_file": str(input_file.resolve()),
        "output_dir": str(output_dir.resolve()),
        "worksheet_count": len(source_wb.worksheets),
        "exported_count": 0,
        "exports": [],
        "status": "success",
    }

    for source_ws in source_wb.worksheets:
        warnings: list[str] = []
        output_file = unique_output_path(output_dir, input_file.stem, source_ws.title)

        try:
            out_wb = Workbook()
            out_ws = out_wb.active
            copy_worksheet(source_ws, out_ws, warnings)
            out_wb.save(output_file)
        except Exception as exc:  # noqa: BLE001 - catch per-sheet errors for manifest
            manifest["status"] = "failed"
            manifest["exports"].append(
                {
                    "sheet_name": source_ws.title,
                    "source_state": getattr(source_ws, "sheet_state", "unknown"),
                    "output_file": str(output_file.resolve()),
                    "max_row": source_ws.max_row,
                    "max_column": source_ws.max_column,
                    "non_empty_cells": count_non_empty_cells(source_ws),
                    "validation": {
                        "status": "failed",
                        "compared_cells": 0,
                        "mismatch_count": 1,
                        "mismatches": [{"cell": "<worksheet>", "source": "copy error", "exported": str(exc)}],
                    },
                    "warnings": warnings,
                }
            )
            continue

        exported_wb = load_workbook(output_file, data_only=False)
        exported_ws = exported_wb[source_ws.title]
        validation = validate_export(source_ws, exported_ws)

        if validation["status"] != "passed":
            manifest["status"] = "failed"

        manifest["exports"].append(
            {
                "sheet_name": source_ws.title,
                "source_state": source_ws.sheet_state,
                "output_file": str(output_file.resolve()),
                "max_row": source_ws.max_row,
                "max_column": source_ws.max_column,
                "non_empty_cells": count_non_empty_cells(source_ws),
                "validation": validation,
                "warnings": warnings,
            }
        )
        manifest["exported_count"] += 1

    manifest_file = output_dir / "split_manifest.json"
    manifest_file.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    manifest["manifest_file"] = str(manifest_file.resolve())
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Split an .xlsx workbook into one .xlsx file per worksheet and validate cell data."
    )
    parser.add_argument("input_file", help="Path to the source .xlsx workbook.")
    parser.add_argument(
        "--output-dir",
        help="Directory for exported workbooks. Defaults to <input_stem>_sheet_exports beside the input file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    input_file = Path(args.input_file).expanduser().resolve()
    output_dir = (
        Path(args.output_dir).expanduser().resolve()
        if args.output_dir
        else input_file.with_name(f"{input_file.stem}_sheet_exports")
    )

    try:
        manifest = split_workbook(input_file, output_dir)
    except Exception as exc:  # noqa: BLE001 - CLI should surface clear JSON error
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(manifest, ensure_ascii=False, indent=2, default=str))
    return 0 if manifest["status"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
