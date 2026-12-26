# CJK-Latin Typesetting, Font Loading, and Scanner Guide

Read this reference when auditing or optimizing Chinese-English (CJK-Latin) mixed text, web font `@font-face` declarations, Cumulative Layout Shift (CLS) fallbacks, subsetting, or `scan_typography.py` runs.

## 1. CJK-Latin mixed typesetting

### Font stack order and optical pairing

Most CJK fonts include embedded Latin glyphs, but their proportions rarely match dedicated UI typefaces. If a CJK font appears first in `font-family`, the browser renders every ASCII letter and digit with that CJK font's built-in Latin set.

```css
/* Wrong: PingFang SC captures English and digits before Inter */
body {
  font-family: "PingFang SC", "Inter", sans-serif;
}

/* Right: Latin UI font (or CSS variable) first, CJK fonts next, generic fallback last */
body {
  font-family: "Inter", "Geist", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", sans-serif;
}
```

When pairing standalone Latin and CJK fonts, check baseline alignment, optical height, and stroke darkness together:

- **Tune Latin scale and weight via `@font-face`, not container `font-weight`:** Han ideographs fill nearly the entire em square, so `16px` Latin glyphs can look slightly small beside Han characters. Scaling the Latin face up (`size-adjust: 104%`) can make its strokes look heavier than the paired CJK font. Do **not** lower `font-weight` on the container (which thins out the CJK glyphs too). Map a dedicated Latin `@font-face` with `unicode-range` to a slightly lighter variable weight or static cut instead:

```css
@font-face {
  font-family: "Paired Latin";
  src: url("/fonts/inter-variable.woff2") format("woff2");
  /* Restrict strictly to Basic Latin, digits, and common punctuation */
  unicode-range: U+0000-00FF, U+2000-206F;
  font-weight: 370; /* Maps slightly lighter strokes onto 400 body text */
  size-adjust: 104%;
  font-display: swap;
}

@font-face {
  font-family: "Paired Latin";
  src: url("/fonts/inter-variable.woff2") format("woff2");
  unicode-range: U+0000-00FF, U+2000-206F;
  font-weight: 650; /* Maps bold/strong (700) without triggering browser faux bold */
  size-adjust: 104%;
  font-display: swap;
}

.cjk-article {
  font-family: "Paired Latin", "Source Han Sans SC", "PingFang SC", sans-serif;
  font-weight: 400;
}
```

Always register a companion bold `@font-face` (such as `font-weight: 650`) when clamping a regular variable face to `370`, so `<strong>` (`700`) uses real bold outlines instead of browser-synthesized faux bold.

### CJK-Latin and CJK-digit spacing (~`1/4 em`)

Following the W3C Chinese Layout Requirements (`clreq`), leave a small gap (up to `1/4` Han character width, comparable to Japanese *shibun-aki*) between Han characters and adjacent Latin letters or Arabic numerals (`已导出 3 个 PNG 文件`).

1. **Progressive CSS approach (`text-autospace`):**
   ```css
   body {
     text-autospace: normal;
   }
   ```
   Supported in Chrome 140+, Safari 18.4+, and Firefox 145+ (off by default). It inserts optical spacing visually without altering the DOM string or copied clipboard text.
2. **Manual space hygiene (when supporting older browsers without `text-autospace`):**
   - Keep spacing consistent within every document and UI screen. Do not mix `"导出PNG文件"` and `"导出 SVG 文件"` in the same panel.
   - **Never** add ASCII spaces before or after full-width CJK punctuation (`，。！？；：「」（）【】《》、`), which already includes built-in glyph whitespace.

### Optical centering for full-width trailing punctuation

Full-width punctuation such as `。`, `，`, and `」` occupies a `1em` square whose ink sits on the left half while the right ~`0.5em` stays blank. In a centered display heading, that `0.5em` trailing blank space counts inside the line box and shifts the visual midpoint **left by ~`0.25em`** (`0.5em / 2`).

Choose the compensation method based on whether the title can wrap onto multiple lines:

```css
/* 1. Guaranteed single-line centered title: offset container start by +0.5em */
.hero-title-single-line {
  text-align: center;
  padding-inline-start: 0.5em;
}

/* 2. Multi-line centered title: pull ONLY the trailing punctuation glyph by -0.5em
   so preceding lines stay centered instead of shifting right */
.hero-title-punct {
  display: inline-block;
  margin-inline-end: -0.5em;
}
```

```html
<h1 class="text-center">
  排版本身就是页面的视觉结构<span class="-mr-[0.5em]">。</span>
</h1>
```

Never use `text-indent` (`indent-*`) for trailing punctuation compensation because `text-indent` shifts only the first line of a multi-line heading. Where browser support permits, `text-spacing-trim: trim-both` or `hanging-punctuation: last` can also trim the trailing glyph box, or you can omit trailing periods on centered display titles.

### CJK word-break protection and number-unit binding

Unlike English, Chinese breaks lines between almost any two Han characters, frequently splitting two-character compounds (`伙伴`, `教育`, `创造`) across line endings.

1. **Fixed display and landing copy:** Check wide, medium, and narrow viewports **from start to end of the paragraph**. Wrap split compounds in `<span class="whitespace-nowrap">` (`white-space: nowrap`) one at a time, then re-check subsequent lines because shifting one compound forward often fixes downstream breaks automatically.
2. **Dynamic lists and user content:** Leave browser default line breaking in place. Wrapping many words with `nowrap` in variable-width cards creates uneven right-edge holes on narrow screens.
3. **Numbers and units:** Always join numbers and units with a non-breaking space (`128&nbsp;GB`, `60&nbsp;Hz`, `24&nbsp;px`) so the unit never wraps onto the start of the next line alone.

## 2. Web font loading and CLS prevention

### FOUT, FOIT, and metric-calibrated fallbacks

With `font-display: swap`, the browser renders a system fallback font immediately and swaps in the web font once downloaded (FOUT, whereas invisible text during load is FOIT). If the fallback font is wider or taller than the web font (such as `Georgia` swapping to `Newsreader`), headings wrap onto an extra line during load and snap back afterward, causing a `+24px` Cumulative Layout Shift (CLS).

- **Framework font loaders (`next/font`):** Next.js `next/font` enables `adjustFontFallback: true` by default and generates metric-calibrated fallback `@font-face` rules automatically. Verify `adjustFontFallback` was not disabled rather than writing duplicate manual fallback `@font-face` rules.
- **Custom `@font-face` stylesheets:** Calibrate a dedicated local fallback `@font-face` per swapping web-font family so horizontal advance and vertical metrics match:

```css
@font-face {
  font-family: "Newsreader";
  src: url("/fonts/newsreader-regular.woff2") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "Newsreader Fallback";
  src: local("Georgia"), local("Times New Roman");
  size-adjust: 94.5%;
  ascent-override: 98%;
  descent-override: 26%;
}

.editorial-heading {
  font-family: "Newsreader", "Newsreader Fallback", Georgia, serif;
}
```

Keep `size-adjust` present alongside `ascent-override` and `descent-override` because Safari added `ascent-override` and `descent-override` later (Safari 27.3), whereas older Safari versions still apply `size-adjust` to match line-wrap width.

### Subsetting, `unicode-range`, and foreign-script leaks

- **Latin vs CJK payload size:** Latin WOFF2 files typically weigh `15 KB`–`60 KB`, whereas full CJK fonts weigh `3 MB`–`25 MB`.
- **Fixed-copy pages:** Subset fonts to the exact characters used on the page.
- **Dynamic pages:** Split fonts into character-range chunks paired with `unicode-range` in `@font-face` so browsers only fetch slices whose code points appear in the DOM.
- **Language-switcher leak guard:** Even one character triggers its entire `unicode-range` slice. An English page with a `"中文"` or `"Ελληνικά"` button styled in the site's custom web font downloads a foreign font chunk just for that menu item. Override language switchers onto system UI fonts (`system-ui, sans-serif`) or inline SVG labels.

## 3. Scanner CLI, rule IDs, and config schema

Run `scripts/scan_typography.py` to detect mechanical typography defects across stylesheets, templates, and mixed CJK-Latin copy.

### CLI usage

```bash
python3 "<skill-dir>/scripts/scan_typography.py" [options] <file_or_dir> [...]
```

| Flag | Purpose |
| --- | --- |
| `--surface auto\|prose\|ui\|display` | Force a typographic surface instead of inferring from file type and selectors (default: `auto`) |
| `--strict-cjk-spacing` | Flag missing spaces at Han–Latin and Han–digit boundaries in addition to intra-file inconsistency |
| `--check-markdown-units` | Also flag breakable number-unit spaces (`128 GB`) inside `.md` / `.mdx` prose (enabled by default for HTML/JSX templates) |
| `--config <path>` | Load a JSON configuration file (`disableRules`, `excludePaths`, `allow`, `strictCjkSpacing`, `checkMarkdownUnits`) |
| `--format text\|json` | Output human-readable lines (default) or structured JSON findings |

### Built-in rule IDs

| Rule ID | Domain | Severity | What it catches |
| --- | --- | --- | --- |
| `clipped-descender-risk` | CSS / Tailwind | P0 | `overflow: hidden` (or `truncate`) combined with tight `line-height` (`<= 1.15`, `leading-none`, or `text-*/none`) that clips `g`, `y`, `p`, `q`, `j` |
| `fixed-px-line-height` | CSS | P1 | Rigid pixel `line-height` below `1.15x` `font-size` on body/UI text (or `< 1.0x` on `>= 32px` display headings) |
| `uncalibrated-webfont` | CSS | P1 | Custom `@font-face` missing `font-display`, or non-`optional` web-font family lacking a paired `size-adjust` / metric-override fallback |
| `cjk-first-font-stack` | CSS | P1 | `font-family` lists a CJK font before Latin fonts (or without a preceding Latin font/variable on non-isolated selectors) |
| `negative-tracking-on-cjk` | CSS | P1 | Negative `letter-spacing` on `:lang(zh)` / CJK selectors that crowds Han characters |
| `justify-without-hyphens` | CSS / Tailwind | P1 | `text-align: justify` or `text-justify` without `hyphens: auto` / `hyphens-auto` |
| `disabled-font-kerning` | CSS | P2 | `font-kerning: none` disabling glyph-pair spacing adjustments |
| `symmetric-heading-margin` | CSS / Tailwind | P2 | Equal non-zero top and bottom heading margins (`margin: 16px 0` or `<h2 class="my-4">`) that weaken section proximity |
| `all-caps-no-tracking` | CSS / Tailwind | P2 | `text-transform: uppercase` or `uppercase` without positive `letter-spacing` / `tracking-wide*` |
| `display-heading-loose-leading` | CSS / Tailwind | P2 | Large display text (`>= 32px`, `>= 2rem`, or `text-4xl`–`text-9xl`) with loose `line-height >= 1.4` (`leading-normal`/`relaxed`/`loose` or `/relaxed`) |
| `inline-code-unscaled` | CSS | P2 | Inline `:not(pre) > code` / `.prose code` left at `1em` / `100%` (or unscaled relative to declared prose `font-size`) |
| `br-in-prose-paragraph` | HTML / JSX | P2 | Hardcoded `<br>` inside `<p>...</p>` prose that breaks unevenly across viewport widths |
| `centered-cjk-trailing-punct` | HTML / JSX | P2 | Centered heading (`<h1>`–`<h6>` with `text-center` or `text-align: center`) ending in full-width punctuation (`。！？，；：`), shifting optical center left by ~`0.25em` |
| `cjk-punct-extra-space` | Copy / Markup | P1 | Erroneous ASCII space adjacent to full-width CJK punctuation (`， `, ` 。`) |
| `inconsistent-cjk-latin-spacing` | Copy / Markup | P1 | Mixed spaced and unspaced Han–Latin/digit boundaries in one file (or missing spaces under `--strict-cjk-spacing`) |
| `breakable-number-unit` | HTML / JSX / MD | P2 | Regular breakable space between a number and unit (`128 GB`, `24 px`, `60 Hz`) instead of `&nbsp;` / `\u00A0` |

### Inline suppression directives and `typography.json`

Suppress intentional exceptions in CSS, HTML/JSX, or Markdown comments:

- `/* typography: ignore-next-line */` or `<!-- typography: ignore-next-line -->`
- `/* typography: ignore-start */` ... `/* typography: ignore-end */`
- `<!-- typography: ignore-start -->` ... `<!-- typography: ignore-end -->`

Example `typography.json`:

```json
{
  "disableRules": ["breakable-number-unit"],
  "excludePaths": ["dist/**", "vendor/**", "**/*.min.css"],
  "allow": ["iPhone16", "3D打印"],
  "strictCjkSpacing": false,
  "checkMarkdownUnits": false
}
```
