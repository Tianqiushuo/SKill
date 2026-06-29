---
name: article-cover-generator
description: Generate a branded article cover from an uploaded article file. AI design templates are allowed for decoration only, but the final PNG MUST be produced by scripts/create_cover.py with the bundled top-left logo and a brand-safe 8-character title (no competitor names). Use this skill whenever the user provides an article/document and asks for an article cover, 8-character Chinese title, headline extraction, adding a company logo to a background image, customizing cover ratio, or writing a generated title onto a cover image. This skill should trigger even when the user simply says to "做封面", "生成文章封面", "写标题到图上", or "根据文章出一张封面".
---

# Article Cover Generator

## Non-negotiable rules (every path)

1. **No competitor brand names** on the cover — not in the 8-character title, not in AI template text, not in subtitles. Use neutral wording (see `assets/brand-blocklist.txt`). For “多品牌优势对比” articles, titles like `物联融合方案评测` or `多品牌接入深解析` are OK; `华为新华三对比` is not.
2. **Company logo is mandatory** — the final cover must show the bundled `assets/company-logo-white-text.png` in the **top-left** (composited by the script). Never rely on AI to draw the logo; never ship checkerboard logo placeholders.

The script enforces rule 1 for titles and rule 2 for the final PNG. **Every deliverable must end with a successful `scripts/create_cover.py` run** (stdout includes `Verified: script-generated PNG...`), then **`scripts/audit_cover.py` must pass** before you show the image to the user.

> **Why users still see wrong posters:** the agent skipped both Python scripts and returned a raw AI/SVG poster (long titles, `华为·新华三`, no real logo). That is not a script bug — follow the **三步交付工作流** below and do not attach unaudited AI images.

## 交付工作流（Mandatory — 必须逐步执行）

Read the article and ask about aspect ratio first (see [Preparation](#preparation) below). Then run **all three steps** in order. Do not skip step 3. Do not return the image to the user until step 3 passes.

### Step 1 — 写 8 字中性标题（不要友商名）

Create `title.txt` in the project directory with **exactly 8 visible Chinese characters**. No punctuation, spaces, or competitor brand names.

Example `title.txt` content:

```text
物联融合方案评测
```

Check against `assets/brand-blocklist.txt`. For comparison articles, use neutral titles like `物联融合方案评测` or `多品牌接入深解析` — never `华为新华三对比`.

### Step 2 — 生成封面（二选一）

Run **one** of these commands from the skill root (`article-cover-generator/`). Both paths composite the bundled logo and draw the title via script.

**Option A — 默认蓝底（推荐）**

```bash
python scripts/create_cover.py --title-file title.txt --aspect-ratio 1.33:1
```

Uses `assets/background.png` + top-left logo + 8-character title. Produces `<8字标题>.png` and `<8字标题>.cover-meta.json`.

**Option B — AI 纯装饰底图（允许，但模板禁止带字/带 logo）**

1. Generate an AI template that is **decoration-only** (prompt: no text, no logos, no brand names, no watermark, no checkerboard placeholders).
2. Save as `ai-template.png`.
3. Run:

```bash
python scripts/create_cover.py --background ai-template.png --title-file title.txt --aspect-ratio 1.33:1
```

Custom AI backgrounds are **not** written to `assets/reuse-pool/`.

Confirm stdout includes:

```text
Verified: script-generated PNG with top-left logo and single 8-character title.
```

### Step 3 — 审计通过后才能交付

Replace the filename and `--title` with your actual 8-character title from step 1:

```bash
python scripts/audit_cover.py "物联融合方案评测.png" --title "物联融合方案评测"
```

- Exit code **0** → safe to deliver `<8字标题>.png` and `<8字标题>.cover-meta.json` to the user.
- Exit code **non-zero** → do **not** deliver; fix the title or rerun step 2.

On Windows, if Chinese paths break in the shell, use UTF-8 `title.txt` and quote paths as shown.

---

## Preparation

Before step 1:

### Invalid — do not deliver

| Symptom | Fix |
| --- | --- |
| Subtitle lists友商 (`华为 × 新华三 × …`) | Remove all template text; use script title only |
| Long headline baked into the template | Regenerate template **without text** |
| No `SUNDRAY` / `信锐技术` in top-left | Run `create_cover.py` on the template PNG |
| Gray checkerboard where logo should be | Regenerate template; run script for real logo |
| Final file is `.svg` only | Export PNG and run script |
| Skipped `create_cover.py` | Run script; do not hand the raw AI template to the user |

1. Read the article (`.md`, `.docx`, `.pdf`, etc.) and understand the theme.
2. Ask whether the user wants the default ratio `1.33:1` or a custom ratio (`4:3`, `16:9`, etc.) before step 2.
3. Then execute [交付工作流](#交付工作流mandatory--必须逐步执行) steps 1 → 2 → 3.

## Fixed Output Rules

These rules are mandatory for every cover:

1. **Title = exactly 8 visible characters** — no punctuation, spaces, quotes, emoji, or line breaks.
2. **Filename = title** — save the final image as `<8字标题>.png` (for example `数智驱动安全未来.png`). The script also writes `<8字标题>.cover-meta.json`; deliver **both** files. Do not use generic names like `cover.png` or `article-cover.png` unless the user explicitly requests a different path.
3. **Secondary beautification only means adding the logo** — do not add extra filters, textures, or unrequested retouching.
4. **Logo must keep its aspect ratio** — the logo may be scaled down, but it must never be stretched, squashed, or otherwise deformed.
5. **Final deliverable = PNG from the script** — AI may help build a template, but the user-facing file must come from `scripts/create_cover.py`. Do not return raw SVG/template files as the final cover.
6. **Title must avoid competitor brand names** — blocked terms live in `assets/brand-blocklist.txt` (华为, 新华三, 思科, 锐捷, 深信服, etc.). Own brand 信锐/SUNDRAY is allowed in the logo asset, not as友商 names in comparison subtitles.

## Workflow details

### Title rules (step 1)

- Prefer a concise, publication-style title that captures the article's core value.
- Do not include punctuation, spaces, quotes, emoji, or line breaks.
- Do not include competitor brand names; rewrite to neutral wording.
- If the article already has a long title, compress to exactly 8 characters — do not copy it verbatim onto the cover.

### Script options (step 2)

- Omit `--output` so the script auto-names the file after the title (`<8字标题>.png`).
- Optional article fallback: `--article path/to/article.md` (still prefer LLM-written `title.txt`).
- Custom output folder: `--output-dir ./covers`
- Custom ratio in step 2 commands: change `--aspect-ratio` to `4:3`, `16:9`, etc.
- Custom logo (rare): `--logo path/to/logo.png` — default is `assets/company-logo-white-text.png`.
- Fixed pixel size: add `--width` and/or `--height`.
- On Windows, always use UTF-8 `title.txt` for Chinese titles.

### After delivery

Return to the user: the 8-character title, aspect ratio, paths to `<8字标题>.png` and `<8字标题>.cover-meta.json`, and confirmation that audit passed.

## Reuse Pool

The skill keeps a reuse pool for generated no-title base images in `assets/reuse-pool/`.

- Each cached file already contains the background and the logo, but does **not** contain title text.
- The shared reuse pool is only used for the bundled default combination: `assets/background.png` + `assets/company-logo-white-text.png`.
- If the user temporarily overrides the background or logo, generate the base image directly instead of writing that custom combination into the shared pool.
- If the user explicitly gives both `width` and `height`, cache by exact size:
  - `bg300x350.png`
  - `bg1920x1080.png`
- If the request is ratio-based instead of an explicit `width` + `height` pair, cache by ratio:
  - `bg16-9.png`
  - `bg4-3.png`
  - `bg1.33-1.png`
- This ratio cache rule also applies when the final output size is derived from the ratio instead of being fully specified up front.
- On a cache hit, reuse the cached no-title base image first, then draw the new title on top.
- On a cache miss, build the base image once, save it into the reuse pool, and use it for the current cover.

## Script Behavior

The script in `scripts/create_cover.py`:

- Uses the bundled `assets/background.png` as the default base image.
- Uses the bundled white-text logo `assets/company-logo-white-text.png` as the default logo asset.
- Keeps the original editable source file at `assets/company-logo.ai`.
- Defaults to the aspect ratio `1.33:1`.
- Accepts `--aspect-ratio` in either decimal or colon format.
- If `--width` / `--height` are omitted, computes output dimensions from the chosen ratio while keeping output area close to the old default size.
- Center-crops the background to the chosen aspect ratio, then resizes before rendering text.
- Defaults `--logo` to the bundled `assets/company-logo-white-text.png` and adds the logo to the top-left corner before drawing the title.
- Uses aspect-fit scaling for the logo, so the logo never gets stretched or squashed.
- Attempts `.ai/.eps/.pdf` logo loading directly first, then falls back in this order: PyMuPDF, ImageMagick, Ghostscript.
- Keeps the title away from the top-left logo area by reserving a safe band under the logo.
- Accepts `--title` or a UTF-8 `--title-file`, then validates exactly 8 visible characters.
- Rejects titles containing competitor brand terms and requires neutral rewording.
- **Defaults output to `<title>.png`** in the current directory (or `--output-dir` when provided).
- Rejects `.svg` output paths to prevent logo-missing vector exports.
- Post-validates each PNG (logo region present, single title block, expected size) and deletes the file if validation fails.
- Finds a Chinese-capable system font on Windows/macOS/Linux, with a `--font` override for custom fonts.
- Draws the title in white with subtle shadow and glow so it remains readable on the background.
- Keeps `--x-ratio` and `--y-ratio` for title placement fine-tuning.
- Saves and reuses cached no-title base images from `assets/reuse-pool/`.
- Only writes into the shared reuse pool when both the background and logo use the bundled defaults, so temporary test assets cannot pollute future runs.
- Uses mixed cache matching:
  - explicit width + height -> exact-size cache
  - any request without both explicit dimensions -> ratio cache

## Good Title Examples

Input theme: intelligent campus security and network modernization  
Output title: `智联校园安全升级`  
Output file: `智联校园安全升级.png`

Input theme: enterprise digital transformation with AI operations  
Output title: `数智运维提质增效`  
Output file: `数智运维提质增效.png`

Input theme: product launch article about secure networking  
Output title: `安全网络焕新启航`  
Output file: `安全网络焕新启航.png`

Input theme: multi-vendor IoT comparison (article mentions Huawei, H3C, etc.)  
Output title: `物联融合方案评测`  
Output file: `物联融合方案评测.png`  
Note: do **not** put vendor names on the cover.

## Quality Checks

Before giving the result to the user:

- Confirm you asked about the aspect ratio before generating the final cover.
- Confirm the title is exactly 8 visible characters.
- Confirm the output filename matches the title (`<标题>.png`).
- Confirm the generated file extension is `.png` (not `.svg`).
- Confirm the output image was created successfully.
- Confirm the output log reports the actual output size and actual aspect ratio.
- Confirm the logo was placed in the top-left corner.
- Confirm the logo remains proportionate and is not deformed.
- Confirm the title does not include competitor brands and does not create commercial risk.
- Confirm all three [交付工作流](#交付工作流mandatory--必须逐步执行) steps completed (title file → `create_cover.py` → `audit_cover.py`).
- Confirm stdout includes `Verified: script-generated PNG...` (proves the script ran end-to-end).
- Confirm `<8字标题>.cover-meta.json` exists beside the PNG.
- Confirm `python scripts/audit_cover.py "<8字标题>.png" --title "<8字标题>"` exits 0.
- If using an AI template: confirm the template had **no text** before scripting; confirm the final PNG has logo + single 8-char title only.
- If the image still shows友商 names, subtitles, or checkerboard logo placeholders, discard and regenerate (template without text, then rerun script).
- Confirm the expected no-title base image exists in `assets/reuse-pool/` after a first-time size or ratio request.
- Confirm a repeat request for the same size or ratio reuses the cached no-title base image.
- If the title overlaps important brand elements, rerun the script with `--x-ratio` or `--y-ratio` adjusted, for example:

  ```bash
  python scripts/create_cover.py --article article.md --title-file title.txt --aspect-ratio 1.33:1 --x-ratio 0.50 --y-ratio 0.48
  ```
