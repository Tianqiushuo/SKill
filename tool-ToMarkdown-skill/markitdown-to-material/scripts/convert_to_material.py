#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Batch convert uploads to UTF-8 Markdown under Material/ using Microsoft MarkItDown.

Content-level conversion only: never renames by changing extension alone for binary formats.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path


def _default_repo_root() -> str:
    env = os.environ.get("MARKITDOWN_REPO", "").strip()
    if env:
        return env
    if sys.platform == "win32":
        return r"D:\GitHub\markitdown"
    return ""


def _import_markitdown():
    try:
        from markitdown import MarkItDown  # type: ignore

        return MarkItDown
    except ImportError:
        root = _default_repo_root()
        if not root:
            raise ImportError(
                "markitdown is not installed. Install with "
                "`pip install -e <repo>/packages/markitdown[all]` "
                "or set MARKITDOWN_REPO to your markitdown clone root."
            ) from None
        src = Path(root) / "packages" / "markitdown" / "src"
        if not src.is_dir():
            raise ImportError(
                f"Expected markitdown sources at {src}. "
                "Clone https://github.com/microsoft/markitdown or set MARKITDOWN_REPO."
            ) from None
        sys.path.insert(0, str(src))
        from markitdown import MarkItDown  # type: ignore

        return MarkItDown


def _output_name(src: Path) -> str:
    """Same basename as input, extension .md (e.g. 1.docx -> 1.md)."""
    return src.with_suffix(".md").name


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Place converted or copied .md files under Material/."
    )
    parser.add_argument(
        "files",
        nargs="+",
        help="Input file paths (documents, spreadsheets, PDFs, etc.).",
    )
    parser.add_argument(
        "--material-dir",
        default="Material",
        help="Output folder name or path (created if missing).",
    )
    parser.add_argument(
        "--base",
        default=".",
        help="Working directory: relative material-dir and defaults resolve here.",
    )
    args = parser.parse_args()

    base = Path(args.base).resolve()
    mat = Path(args.material_dir)
    if not mat.is_absolute():
        mat = base / mat
    mat.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    converter = None
    for raw in args.files:
        src = Path(raw).expanduser()
        if not src.is_file():
            errors.append(f"Not a file or missing: {src}")
            continue

        out_name = _output_name(src)
        dest = mat / out_name

        ext = src.suffix.lower()
        if ext == ".md":
            shutil.copy2(src, dest)
            print(f"COPY  {src} -> {dest}")
            continue

        if converter is None:
            MarkItDown = _import_markitdown()
            converter = MarkItDown()

        try:
            result = converter.convert(str(src))
        except Exception as e:  # noqa: BLE001 — surface per-file failures
            errors.append(f"{src}: {e}")
            continue

        text = getattr(result, "text_content", None)
        if text is None:
            errors.append(f"{src}: converter returned no text_content")
            continue

        dest.write_text(text, encoding="utf-8", newline="\n")
        print(f"CONV  {src} -> {dest}")

    for line in errors:
        print(f"ERROR {line}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
