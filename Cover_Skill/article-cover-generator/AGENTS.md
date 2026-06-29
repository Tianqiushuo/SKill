# Article Cover Generator — agent instructions

Follow `SKILL.md` → **交付工作流（三步）**:

1. Write `title.txt` (8 neutral characters, no competitor brands).
2. `python scripts/create_cover.py --title-file title.txt --aspect-ratio 1.33:1` (or `--background ai-template.png`).
3. `python scripts/audit_cover.py "<8字标题>.png" --title "<8字标题>"` — deliver only if exit 0.

Do **not** return raw AI posters/SVG without running steps 2 and 3.
