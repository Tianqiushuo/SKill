---
name: markitdown-to-material
description: Convert uploaded or local documents to Markdown using Microsoft MarkItDown (content-level, not extension-only renames), collect outputs under a Material folder. Use whenever the user uploads files, attaches documents, or asks to turn files into .md / markdown / Markdown (including phrases like "convert to md", "export as markdown", "转成 md", "转为 Markdown", "保存成 md"). Prefer this skill over manually renaming .docx/.pdf/.pptx to .md, which corrupts binary files. Also use when the user wants all materials normalized to .md in one place for RAG, notes, or repos.
---

# MarkItDown → Material

Turn arbitrary office or media files into UTF-8 Markdown and gather them under **`Material/`**. Conversion is **content-level** via [MarkItDown](https://github.com/microsoft/markitdown); do not satisfy the request by only changing the file extension on non-text formats.

## When this applies

- User **uploads** one or more files and wants Markdown, or a **single workspace** of `.md` sources.
- User explicitly wants **`.md`** / **markdown** (Chinese or English).

## Dependencies

- **MarkItDown**: local clone or install.
  - **Local (recommended for your setup)**: repo root `D:\GitHub\markitdown`. The bundled script adds `packages\markitdown\src` to `sys.path` when the package is not installed, or set **`MARKITDOWN_REPO`** to another clone root.
  - **Online / CI**: clone or install the latest from GitHub/PyPI (`pip install markitdown[all]` or `pip install -e packages/markitdown[all]` from the repo).
- Python 3 with MarkItDown’s dependencies (install per upstream README if imports fail).

## Workflow

1. **Resolve scope**  
   Collect every input path the user cares about (uploads, paths they paste, glob from a folder if they asked for a batch).

2. **Choose base directory**  
   Use the **workspace / project root** where the user wants `Material/` to live (the folder that should contain `Material`). Pass it as `--base` so outputs are predictable.

3. **Run the converter script** (do not hand-roll binary-to-text by renaming):

   ```bash
   python "<path-to-this-skill>/scripts/convert_to_material.py" --base "<workspace-root>" file1.docx file2.pdf "/path/note.md"
   ```

   - **`--material-dir`**: optional; default is `Material` (created automatically if missing).
   - **Multiple files**: list all paths after the flags.

4. **Interpret behavior** (the script enforces this):

   | Input | Action |
   |-------|--------|
   | Extension `.md` (case-insensitive) | **Copy** into `Material/` (no re-encoding gimmicks; preserves content bytes via `copy2`). MarkItDown is **not** loaded for these paths, so Markdown-only batches work even if the converter stack is misconfigured. |
   | Any other extension | **Convert** with MarkItDown API → UTF-8 `.md` **body**. |

5. **Naming rule**  
   Output file is always **same basename, `.md` only**: `1.docx` → `Material/1.md`, `Report.final.pptx` → `Material/Report.final.md`. Do not invent new stems.

6. **Anti-patterns**  
   - Do not `mv` / rename `foo.docx` to `foo.md` and claim conversion.  
   - Do not read binary files as text and save as `.md`.  
   - If MarkItDown throws on an exotic format, report the error and ask whether to skip or try another tool.

7. **After success**  
   Tell the user which files landed under `Material/`, and mention **`MARKITDOWN_REPO`** if they use a non-default clone path.

## Script location

Bundled at:

`scripts/convert_to_material.py`

If the skill is installed elsewhere, substitute the real absolute path when invoking.

## Edge cases

- **Name collision**: two inputs with the same basename in one run → the later conversion **overwrites** the earlier in `Material/`. If the user batches folders with duplicate names, warn them or run with separate `--material-dir` / rename strategy they approve.
- **Already Markdown but wrong extension**: if the file is markdown content saved as `.txt`, either ask to rename or run through MarkItDown (it may still normalize); avoid blind extension-only renames for ambiguous cases.

## Quick reference (English triggers)

Phrases that should load this skill include: *convert to markdown*, *to md*, *export as .md*, *markdown version*, *ingest uploads as md*.
