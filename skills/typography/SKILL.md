---
name: typography
description: Audit and optimize web, product UI, and mixed Chinese-English (CJK-Latin) typography across CSS, Tailwind, HTML/JSX/Vue/Svelte templates, and rendered screens. Checks and fixes visual hierarchy and proximity spacing, column measure, unitless line-height and descender clipping, size-tuned tracking and kerning, typographic color and variable weights, paragraph rag and line breaking, typeface selection, font pairing, perceived x-height and inline code scaling, dense UI type scales, CJK-Latin typesetting, and web font loading (FOUT/FOIT, CLS fallback metrics, subsetting, and unicode-range leaks). Use when asked to check, audit, fix, or polish typography, font pairing, type scales, line breaks and tracking, CJK-English mixed text, or font loading (e.g. "检查文字排版", "优化页面排版", "字体搭配与字号体系", "断行与字距优化", "审查中英混排", "audit typography", "fix font loading CLS"). Not for wording or API doc truth (use plain-wording), README structure (use readme-craft), or non-typographic restyling.
---

# Typography

Audit and optimize typography so pages communicate structure before a reader reads a single word, long passages stay effortless to scan, dense interfaces separate roles cleanly, mixed Chinese-English text sits harmoniously, and web fonts load without shifting layout.

## Modes

| Request | Mode | Output |
| --- | --- | --- |
| "Check / audit / review typography" | **Audit** | Prioritized P0/P1/P2 report with exact `file:line`, surface, visual impact, and concrete fix (no edits unless requested) |
| "Optimize / fix / polish typography" | **Optimize** | Targeted audit, token-first CSS/Tailwind/markup edits, and scanner plus build/render verification |

Write reports in the language of the user's request while quoting code, selectors, and inspected copy verbatim.

## Surfaces and boundaries

Classify each target into one of three typographic surfaces before auditing or editing. Rules that help a 1,500-word article hurt a dense sidebar or a 48px hero headline.

| Surface | What belongs here | Typographic priority |
| --- | --- | --- |
| **Long-form prose (`prose`)** | Articles, documentation bodies, blog posts, changelogs, multi-paragraph chat or AI replies | Comfortable measure (`45ch`–`65ch` / `35ic`–`45ic`), generous unitless `line-height` (`1.5`–`1.8`), even rag (`text-wrap: pretty`), optically scaled inline `code` |
| **Dense product UI (`ui`)** | App shells, sidebars, settings panels, tables, badges, menus, tool-call logs, status bars | Fine `1px` small-size steps (`11px`–`16px`), proximity grouping over divider clutter, unclipped descenders on `overflow: hidden` controls, `tabular-nums` alignment, `I`/`l`/`1` legibility |
| **Display and landing (`display`)** | Hero headlines, section headers, marketing callouts, all-caps micro-labels | Tighter unitless `line-height` (`1.05`–`1.25`), negative tracking on large titles, positive tracking on small all-caps labels, intentional phrase breaks or `text-wrap: balance`, optical centering for trailing CJK punctuation |

Do **not** modify:

- prose wording, grammar, project terminology, or API contract truth (use `plain-wording`)
- repository README content architecture or package-registry portability (use `readme-craft`)
- brand color palettes, page layout architecture, animations, or illustrations unrelated to text legibility and hierarchy
- verbatim user data, external log payloads, or code identifiers

## Core typography contract

- For detailed rules, CSS/Tailwind patterns, recommended pairings, type-scale recipes, and before/after diffs across hierarchy, spacing, breaking, and perceived size, read [Hierarchy, spacing, line breaking, and type scales](references/typography-rules.md).
- For CJK-Latin mixed typesetting, punctuation compensation, word-break protection, web font CLS calibration, subsetting, and scanner reference, read [CJK-Latin typesetting, font loading, and scanner guide](references/cjk-and-loading.md).

### 1. Hierarchy and proximity

1. **Pass the zoom-out squint test.** When zoomed out until letters blur, headings, gray body blocks, light list blocks, indented quotations, and section pauses must remain visually distinct through space and typographic density alone.
2. **Pull space and styling levers deliberately.** Build hierarchy with space (margin, padding, indentation, position) and styling (size, weight, color) for structure first and aesthetics second. Do not stack size, bold weight, accent color, uppercase, and underlines in one cluster.
3. **Group by proximity (inner tight, outer loose).** Place headings markedly closer to the text they introduce than to the preceding section (for example, `22px` above and `6px` below lets even a `15px` H4 stand apart from `15px` body prose). Keep intra-item spacing (`4px` between a setting title and its description) far tighter than inter-item spacing (`24px` between settings) so groups read cleanly without divider lines.

### 2. Measure, rhythm, tracking, and typographic color

1. **Cap prose measure with font-relative units.** Constrain Latin prose to `45ch`–`65ch` (two to three lowercase alphabets, roughly `450px`–`660px` at `16px` Inter) and CJK prose to `35ic`–`45ic` (about `40ic`, or `640px` for 40 Han characters at `16px`). Font-relative `ch` and `ic` scale the column automatically when `font-size` changes.
2. **Scale line-height with column width and font size.** Use unitless `line-height` (`1.5`–`1.75` for Latin prose, `1.6`–`1.8` for CJK prose, `1.05`–`1.25` for `32px+` display headings). Widen `line-height` when a column grows wider so the eye does not skip or repeat lines on return. Never pair `line-height: 1` (or tight fixed-pixel leading) with `overflow: hidden` where `g`, `y`, `p`, `q`, `j` descenders get clipped.
3. **Tune tracking by optical size and case.** Tighten large display titles (`letter-spacing: -0.02em` to `-0.03em`), open small all-caps labels (`0.06em` to `0.1em`), keep kerning enabled (`font-kerning: normal`), and never apply negative Latin tracking to CJK body text.
4. **Adjust typographic color before graying out contrast.** When a paragraph looks too dark, open `line-height` slightly or pick an intermediate variable-font weight (such as `450` between `400` and `500`) instead of dropping text color into low-contrast gray.

### 3. Paragraph breaking and rag

1. **Prevent single-word runts and ragged notches.** Browser greedy (first-fit) breaking packs each line independently. Start with native CSS: `text-wrap: balance` on multi-line headings and short callouts, and `text-wrap: pretty` on body paragraphs. On landing heroes where phrasing outweighs equal line length, break by complete clause or sentence. For publication-grade static prose where native breaking falls short, use a paragraph-wide engine: **Good Rag** for left-aligned rags (jointly tuning breaks, micro tracking, and word spacing) or **Justif** for Knuth–Plass justified text.
2. **Avoid unhyphenated narrow justification.** Never apply `text-align: justify` to narrow responsive columns without `hyphens: auto` (or paragraph-wide justification), because greedy breaking stretches 3- or 4-word lines into wide rivers of whitespace.
3. **Use non-breaking ties instead of fluid `<br>`.** Hardcoded `<br>` tags inside responsive paragraphs break mid-line when screen width changes. Use `&nbsp;` (`\u00A0`) to keep inseparable pairs (`128&nbsp;GB`, `24&nbsp;px`, version tags, short label tails) together.

### 4. Typeface selection, perceived size, and type scales

1. **Verify small-size UI legibility and numeric alignment.** Test candidate UI fonts on full screens and `11px`–`13px` menus to confirm `I`, `l`, and `1` stay distinct and `r` + `n` never merge (`morning` vs `moming`). Use monospace fonts for code, shortcuts, and version tags, and enable `font-variant-numeric: tabular-nums` on proportional UI numbers that align vertically.
2. **Match perceived `x-height`, not raw `font-size`.** `font-size` scales the invisible em square, so a high `x-height` sans (`Inter` at `8.7px` / `16px`) looks much larger and heavier than a low `x-height` serif (`Halant` at `7.3px`, `Newsreader` at `7.1px`) or wide monospace font. Step inline `code` down optically (`0.875em`–`0.92em`, such as `14px` inside `16px` prose) and use `font-size-adjust` or optical tokens when pairing contrasting fonts.
3. **Give dense UI fine steps at the small end.** Coarse prose scales (`12px`, `14px`, `16px`) starve dense interfaces. Use `1px` steps between `11px` and `16px` (or bootstrap from `11px`, `13px`, `14px`, and `15px`) with role-matched leading, while consolidating arbitrary one-off sizes into tokens.

### 5. CJK-Latin mixed typesetting

1. **Harmonize font stack order, scale, and weight.** List preferred Latin fonts before CJK fonts in `font-family` so Latin text does not fall back to generic CJK-embedded Latin glyphs. Balance optical size and stroke weight via `@font-face` (`unicode-range` plus `size-adjust`) rather than changing container `font-weight`.
2. **Maintain clean ~`1/4 em` CJK-Latin spacing.** Enable `text-autospace: normal` as progressive enhancement or keep manual spacing consistent across Han–Latin and Han–digit boundaries (`已导出 3 个 PNG 文件`). Never insert ASCII spaces next to full-width CJK punctuation (`，。！？；：「」（）`).
3. **Compensate optical center and compound breaks.** Full-width trailing punctuation (`。`) carries ~`0.5em` of right-side blank space, shifting the visual center of a centered heading left by ~`0.25em`. Compensate single-line centered titles with `padding-inline-start: 0.5em`, or wrap only the trailing glyph on multi-line centered titles in `margin-inline-end: -0.5em` (or omit the trailing period). On fixed hero copy, inspect wide, medium, and narrow widths front-to-back and protect split CJK compounds sequentially with `white-space: nowrap`, leaving dynamic lists and user text unwrapped.

### 6. Web font loading and CLS prevention

1. **Calibrate fallback metrics to prevent layout shift.** Set explicit `font-display` (`swap` or `optional`) on custom `@font-face` rules and define a matched local fallback `@font-face` using `size-adjust`, `ascent-override`, and `descent-override` (keeping `size-adjust` present for older Safari builds that lack metric overrides). When a project already loads fonts through `next/font` (where `adjustFontFallback: true` calibrates fallback metrics automatically), verify that option remains enabled instead of duplicating fallback `@font-face` rules by hand.
2. **Subset, slice, and isolate foreign-script triggers.** Subset fonts for fixed-copy landing pages and use `unicode-range` slices for dynamic sites (especially multi-megabyte CJK fonts). Style single foreign-script glyphs in language switchers (such as `中` or `Ελληνικά`) with system fonts or SVG so an English page never downloads an entire CJK or Greek font slice for one button label.

## Workflow: auditing and optimizing typography

### Step 1 — Inventory surfaces, styling stack, and locales

Inspect the repository before proposing rules or edits:

1. **Styling and tokens:** CSS variables, Tailwind config (`theme.fontSize`, `fontFamily`, `@tailwindcss/typography`), global stylesheets, and component primitives (`Text`, `Heading`, `Badge`, `Code`).
2. **Font pipeline:** `@font-face` declarations, framework font loaders (`next/font`, `@fontsource`, `<link rel="preload">`), fallback stacks, and subset/`unicode-range` setup.
3. **Surfaces and locales:** Identify which routes or components are `prose`, `ui`, or `display`, and whether the product renders English, CJK, or bilingual mixed copy.

### Step 2 — Run the bundled typography scanner

Run the zero-dependency Python 3 scanner to surface mechanical defects across stylesheets, templates, and mixed CJK-Latin copy with exact `file:line` locations (resolve `<skill-dir>` to the directory containing this `SKILL.md`):

```bash
# Scan stylesheets, templates, and Markdown docs with automatic surface hints
python3 "<skill-dir>/scripts/scan_typography.py" src/ styles/
# Enforce strict CJK-Latin spacing checks when CSS text-autospace is not used
python3 "<skill-dir>/scripts/scan_typography.py" --strict-cjk-spacing src/ docs/
# Audit a specific surface or emit JSON for CI / structured reporting
python3 "<skill-dir>/scripts/scan_typography.py" --surface ui --format json src/components/
# Load project allowlists, disabled rules, or excluded paths
python3 "<skill-dir>/scripts/scan_typography.py" --config typography.json src/
```

See [Scanner CLI, rule IDs, and config schema](references/cjk-and-loading.md#scanner-cli-rule-ids-and-config-schema) for all rule IDs and inline suppression directives (`typography: ignore-next-line`, `ignore-start`, `ignore-end`).

### Step 3 — Perform structural and rendered checks

The scanner catches code-level patterns, not visual density or viewport-specific line wraps. Always pair it with manual review:

1. **Token and scale coherence:** Count distinct `font-size` and `line-height` pairs across components to spot chaotic sprawl (`11.5px`, `12.5px`, `13px`, `13.5px`, `17px`) or coarse Tailwind defaults inside dense UI.
2. **Rendered viewport check (when preview or browser tools exist):**
   - Run the zoom-out squint check for section hierarchy and proximity grouping.
   - Test narrow (`375px`), medium (`768px`), and wide (`1440px`) viewports for unconstrained prose width, ragged notches or orphaned single-word runts (confirming `text-wrap: balance` / `pretty` or paragraph-wide rag tooling where needed), broken CJK two-character compounds in hero headings, and `g`/`y`/`p` descender clipping in buttons, tabs, and badges.
   - Check network font requests and layout stability during cold loads to confirm language switchers do not pull unused `unicode-range` slices and fallback swaps do not jump headings.
   - If no rendered preview is available, state clearly in the report that findings come from static code analysis only.

### Step 4 — Report or apply systematic fixes

#### In Audit mode

Rank findings by reader impact (**P0** clipped text, broken legibility, severe CLS, multi-MB wasted font downloads -> **P1** unconstrained prose width, broken proximity hierarchy, unscaled inline code, rivered justification, inconsistent CJK-Latin spacing -> **P2** tracking, kerning, `text-wrap`, optical punctuation polish):

1. Give exact `file:line`, surface (`prose` / `ui` / `display`), rule broken, visual effect, and copy-pasteable fix.
2. Distinguish **token/system fixes** (updating a shared scale, prose class, or `@font-face` fallback) from **local patches** (fixing one heading's break or punctuation offset).
3. List what was scanned, whether rendered viewports were verified, and any intentional exemptions.

#### In Optimize mode

1. Fix design tokens, `@font-face` fallbacks, and shared typography primitives first rather than scattering inline overrides across leaf components.
2. When adding `white-space: nowrap` to fixed CJK display copy, adjust from the start of the sentence forward across breakpoints because each protected word shifts later line breaks.
3. Re-run `scan_typography.py`, run the project's build/lint/test checks, and re-verify rendered viewports when available.

## Traps

- **Forcing `16px` / `1.5` prose defaults onto every surface:** `1.5` leading splits a `48px` headline apart, while a `12px / 14px / 16px` scale lacks the `11px`–`16px` granularity dense apps need.
- **Using CSS `widows` and `orphans` to fix paragraph runts:** `widows` and `orphans` only control how many lines stay together across page or multi-column breaks, not a single word stranded on the last line of a web paragraph (use `text-wrap: pretty` or `&nbsp;`).
- **Putting CJK fonts ahead of Latin fonts in `font-family`:** Listing `PingFang SC` or `Noto Sans SC` first renders all English letters and digits with the CJK font's built-in Latin glyphs instead of your chosen Latin UI font.
- **Over-wrapping dynamic CJK text with `nowrap`:** Protecting compounds works on fixed hero copy, not user-generated lists or narrow cards where rigid non-breaking spans leave huge ragged gaps.
- **Triggering a multi-MB font slice for one menu word:** Rendering `"中文"` or `"Ελληνικά"` inside a language picker that inherits the web font downloads an entire `unicode-range` chunk on pages that never use that script.
- **Lowering contrast instead of adjusting typographic color:** Fixing a heavy paragraph with `color: #888` harms readability, whereas opening `line-height` from `1.45` to `1.65` or stepping variable weight from `500` to `450` lightens the block cleanly.
