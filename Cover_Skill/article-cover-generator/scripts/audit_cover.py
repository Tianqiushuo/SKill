#!/usr/bin/env python3
"""Audit a cover PNG before delivery. Rejects AI posters that skip create_cover.py."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
MODULE_PATH = SCRIPT_DIR / "create_cover.py"
GENERATOR_ID = "article-cover-generator/create_cover.py"


def load_create_cover():
    spec = importlib.util.spec_from_file_location("create_cover", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_cover_meta(cover_path: Path) -> tuple[dict | None, list[str]]:
    cc = load_create_cover()
    meta_path = cc.cover_meta_path_for(cover_path)
    errors: list[str] = []

    if not meta_path.exists():
        errors.append(
            f"Missing sidecar metadata `{meta_path.name}`. "
            "This PNG was not produced by scripts/create_cover.py — do not deliver it."
        )
        return None, errors

    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        errors.append(f"Invalid metadata JSON: {meta_path}")
        return None, errors

    if payload.get("generator") != GENERATOR_ID:
        errors.append(
            f"Metadata generator mismatch ({payload.get('generator')!r}); expected {GENERATOR_ID!r}."
        )

    return payload, errors


def detect_multicolor_logo_mark(image, box: tuple[int, int, int, int], min_pixels: int = 12) -> bool:
    """SUNDRAY icon uses saturated red/blue/green/yellow segments."""
    region = image.crop(box).convert("RGB")
    colorful = 0
    for red, green, blue in region.getdata():
        if max(red, green, blue) - min(red, green, blue) >= 55 and max(red, green, blue) >= 90:
            colorful += 1
    return colorful >= min_pixels


def audit_deliverable_cover(
    cover_path: Path,
    *,
    expected_title: str | None = None,
    max_script_long_edge: int = 400,
) -> list[str]:
    cc = load_create_cover()
    errors: list[str] = []

    meta, meta_errors = load_cover_meta(cover_path)
    errors.extend(meta_errors)

    if cover_path.suffix.lower() != ".png":
        errors.append("Deliverable must be a .png from scripts/create_cover.py.")

    if not cover_path.exists():
        errors.append(f"File not found: {cover_path}")
        return errors

    try:
        from PIL import Image
    except ImportError:
        errors.append("Pillow is required to audit covers.")
        return errors

    cover = Image.open(cover_path).convert("RGB")
    width, height = cover.size
    long_edge = max(width, height)

    if meta is not None:
        if meta.get("title") != expected_title and expected_title is not None:
            errors.append(f"Metadata title {meta.get('title')!r} does not match --title {expected_title!r}.")
        if meta.get("width") != width or meta.get("height") != height:
            errors.append(
                f"Metadata size {meta.get('width')}x{meta.get('height')} does not match image {width}x{height}."
            )
        title_to_check = expected_title or str(meta.get("title", ""))
    else:
        title_to_check = expected_title or cc.strip_invisible_and_punctuation(cover_path.stem)

    if meta is None and long_edge > max_script_long_edge:
        errors.append(
            f"Image is {width}x{height}px with no script metadata — likely a full AI poster, not create_cover.py output."
        )

    logo_box = (0, 0, max(1, int(width * 0.42)), max(1, int(height * 0.28)))
    logo_pixels = cc.count_logo_area_pixels(cover, logo_box)
    if logo_pixels < 40:
        errors.append("Top-left logo area is empty; expected bundled SUNDRAY white logo.")

    if not detect_multicolor_logo_mark(cover, logo_box):
        errors.append(
            "Top-left is missing the SUNDRAY multicolor icon; likely only AI text/placeholders, not the real logo."
        )

    text_bands = cc.estimate_text_row_bands(cover)
    if text_bands > 4:
        errors.append(
            f"Detected {text_bands} text rows; poster-style layout with subtitles is not allowed. "
            "Use a text-free AI template, then run scripts/create_cover.py."
        )

    stem = cc.strip_invisible_and_punctuation(cover_path.stem)
    if len(stem) != 8:
        errors.append(
            f"Filename must be an 8-character title (got {len(stem)} visible chars: {stem!r})."
        )

    if len(cc.strip_invisible_and_punctuation(title_to_check)) == 8:
        blocked = cc.first_blocked_brand_term(title_to_check)
        if blocked is not None:
            errors.append(f"Title contains blocked competitor brand term `{blocked}`.")

    blocked_in_name = cc.find_all_blocked_brand_terms(cover_path.stem)
    if blocked_in_name:
        errors.append(f"Filename contains blocked brand terms: {', '.join(blocked_in_name)}.")

    return errors


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit a cover PNG before returning it to the user.")
    parser.add_argument("cover", type=Path, help="Path to the cover PNG.")
    parser.add_argument("--title", help="Expected 8-character title.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    errors = audit_deliverable_cover(args.cover, expected_title=args.title)
    if errors:
        print("Cover audit FAILED:", file=sys.stderr)
        for item in errors:
            print(f"- {item}", file=sys.stderr)
        print(
            "\nFix: run scripts/create_cover.py (see SKILL.md Path A or Path B). "
            "Do not deliver raw AI poster/SVG images.",
            file=sys.stderr,
        )
        return 1

    print("Cover audit PASSED: script metadata present; PNG looks brand-safe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
