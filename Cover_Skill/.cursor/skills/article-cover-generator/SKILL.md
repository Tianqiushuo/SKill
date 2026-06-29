---
name: article-cover-generator
description: Generate a branded article cover from an uploaded article file. Use this skill whenever the user provides an article/document and asks for an article cover, 8-character Chinese title, headline extraction, or writing a generated title onto the provided blue SUNDAY/信锐技术 background image. This skill should trigger even when the user simply says to "做封面", "生成文章封面", "写标题到图上", or "根据文章出一张封面".
---

# Article Cover Generator

Use this skill to turn an uploaded article file into a branded cover image using the bundled blue SUNDAY/信锐技术 background (`assets/background.png`).

## Fixed Output Rules

These rules are mandatory for every cover:

1. **Output size: 250×195 px** — always output a cover at exactly 250 pixels wide and 195 pixels tall. The script center-crops the bundled background to the matching aspect ratio, then resizes before drawing text. Do not change this size unless the user explicitly requests it.
2. **Filename = title** — save the final image as `<8字标题>.png` (for example `数智驱动安全未来.png`). Do not use generic names like `cover.png` or `article-cover.png` unless the user explicitly requests a different path.

## Workflow

1. Locate and read the user's article file.
   - For plain text or Markdown, read it directly.
   - For `.docx` or `.pdf`, use the available document/PDF tools or skills to extract the article text first.
   - If the article is very long, focus on the title, headings, introduction, conclusion, and repeated keywords.

2. Create one Chinese headline with exactly 8 visible characters.
   - Prefer a concise, publication-style title that captures the article's core value.
   - Do not include punctuation, spaces, quotes, emoji, or line breaks.
   - Count English letters and numbers as visible characters if they are truly needed, but prefer Chinese characters.
   - If the article already has a title, rewrite or compress it to exactly 8 characters instead of copying it unchanged.

3. Generate the cover by running the bundled script. Omit `--output` so the script auto-names the file after the title:

   ```bash
   python .cursor/skills/article-cover-generator/scripts/create_cover.py --article path/to/article.md --title-file title.txt
   ```

   This produces `数智驱动安全未来.png` when the title is `数智驱动安全未来`.

   To write into a specific folder:

   ```bash
   python .cursor/skills/article-cover-generator/scripts/create_cover.py --article path/to/article.md --title-file title.txt --output-dir ./covers
   ```

   On Windows terminals, prefer a UTF-8 title file if Chinese command arguments appear garbled.

4. Return the generated image path and the 8-character title to the user.

## Script Behavior

The script in `scripts/create_cover.py`:

- Uses `assets/background.png` as the default base image (Wi-Fi 7 / AI tech background with SUNDAY logo).
- **Always** center-crops the background, resizes to **250×195 px**, then renders text.
- Accepts `--title` or a UTF-8 `--title-file`, then validates exactly 8 visible characters.
- **Defaults output to `<title>.png`** in the current directory (or `--output-dir` when provided).
- Finds a Chinese-capable system font on Windows/macOS/Linux, with a `--font` override for custom fonts.
- Draws the title in white with subtle shadow and glow so it remains readable on the blue background.
- Places the title in the open center area, away from the top-left logo and top-right graphics.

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

## Quality Checks

Before giving the result to the user:

- Confirm the title is exactly 8 visible characters.
- Confirm the output filename matches the title (`<标题>.png`).
- Confirm the output image is exactly **250×195 px**.
- Confirm the output image was created successfully.
- If the title overlaps important brand elements, rerun the script with `--x-ratio` or `--y-ratio` adjusted, for example:

  ```bash
  python .cursor/skills/article-cover-generator/scripts/create_cover.py --article article.md --title-file title.txt --x-ratio 0.50 --y-ratio 0.48
  ```
