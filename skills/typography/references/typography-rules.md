# Hierarchy, Spacing, Line Breaking, and Type Scales

Read this reference when auditing or optimizing visual hierarchy, measure, line-height, tracking, paragraph line breaks, typeface selection and pairings, perceived font size, or dense UI type scales.

## 1. Visual hierarchy and proximity

### The zoom-out squint check

Before reading words, a page communicates structure through spatial gaps, indentation, and blocks of gray:

- **Bold headings** anchor section starts with higher stroke density.
- **Body paragraphs** form even gray rectangles.
- **Indented blocks** signal long quotations or a change of speaker through wider horizontal margins alone, even without quotation marks or size changes.
- **Short lists** leave open right-hand whitespace and read lighter than prose.
- **Section gaps** create unmistakable pauses between topics.

If zooming out to 25% turns the page into one uniform gray slab, fix spacing ratios and indentation before adding decorative dividers, colored boxes, or extra font weights.

### Proximity ratios (inner tight, outer loose)

Readers group elements that sit close together. Use asymmetric vertical spacing so headings bind to the content below them rather than floating halfway between sections:

```css
/* Heading sits 3x-4x closer to its own section than to the previous section */
.prose h4 {
  font-size: 0.9375rem; /* 15px — can match body size when proximity is clear */
  font-weight: 600;
  margin-block-start: 22px;
  margin-block-end: 6px;
}

/* Settings row: tight 4px label-to-description gap, wide 24px row-to-row gap */
.setting-list {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.setting-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
```

| Pattern | Defect | Fix |
| --- | --- | --- |
| Equal margin above and below headings (`margin: 16px 0` or Tailwind `my-4`) | Heading floats ambiguously between sections | Set top margin `2.5x`–`4x` larger than bottom margin (`24px` top, `8px` bottom) |
| Divider lines between every setting row with uniform `12px` gaps | Visual clutter and weak label-description binding | Tighten label-description gap to `4px`, widen item gap to `20px`–`24px`, and drop dividers |
| Bold + accent color + underline + larger size on one label | Competing emphasis flattens the whole panel | Pull one or two levers at a time (space alone or weight + space) |

## 2. Measure, line-height, tracking, and typographic color

### Column measure (`ch` and `ic`)

Wide unconstrained lines force the eye to travel too far back to the left edge, causing skipped or repeated lines.

- **Latin prose:** Aim for two to three lowercase alphabets per line (`45ch`–`65ch`, roughly `450px`–`660px` in `16px` Inter). Note that `1ch` equals the advance width of `0`, which is wider than average lowercase letters, so `65ch` holds slightly more than 65 characters.
- **CJK prose:** Aim for 35 to 45 Han characters per line (`35ic`–`45ic`, roughly `640px` for `40ic` at `16px`). `1ic` equals the advance width of `水` (usually `1em`) and scales automatically when `font-size` changes.
- **Mixed-width layouts:** Keep body paragraphs inside the prose measure while letting tables, maps, figures, and code blocks break out into a wider container.

### Unitless line-height and descender safety

Line-height measures baseline-to-baseline distance. Letters such as `g`, `y`, `p`, `q`, and `j` extend below the baseline as descenders, while `b`, `d`, and `h` rise above `x-height` as ascenders.

- **Always prefer unitless `line-height`** on scalable text so leading grows with `font-size`. A fixed `line-height: 24px` looks airy at `14px` but collapses inter-line whitespace when a heading scales to `24px`.
- **Guard `overflow: hidden` controls:** Buttons, badges, chips, and single-line truncated labels with `line-height: 1` (`leading-none`) plus `overflow: hidden` slice off the bottoms of `g`, `y`, and `p`. Use `line-height >= 1.25` (or add vertical padding without tight height clipping) and test with the string `"paying"`.
- **Couple leading to measure and size:** Wider columns need looser leading (`1.6`–`1.75`). Large display headings (`36px`–`64px`) need tighter leading (`1.05`–`1.2`) so two-line titles hold together as one unit.

### Tracking, kerning, and typographic color

| Element | Recommended `line-height` | Recommended `letter-spacing` | Reason |
| --- | --- | --- | --- |
| Display hero (`40px`–`64px`) | `1.05`–`1.15` | `-0.02em` to `-0.035em` | Optical gaps between letters grow obvious at large sizes |
| Section heading (`20px`–`32px`) | `1.2`–`1.3` | `-0.01em` to `-0.02em` | Keeps multi-word headings compact without colliding |
| Body prose (`15px`–`17px`, Latin) | `1.5`–`1.7` | `0` (font default) | Most Latin text faces are spaced for `0` at body sizes |
| Body prose (`15px`–`17px`, CJK) | `1.65`–`1.85` | `0` (never negative) | Dense square Han glyphs need open vertical breathing room |
| All-caps micro-label (`10px`–`12px`) | `1.2`–`1.4` | `+0.06em` to `+0.1em` | Capital letters sit tightly together and read cleaner with air |

- **Inter dynamic tracking caveat:** Values such as `letter-spacing: -0.011em` at `15px` come from `Inter Variable`'s official optical tracking curve (used in Linear's issue prose preset). Keep general Latin body prose at `0` unless the chosen typeface explicitly documents a dynamic tracking table.
- **Kerning vs tracking:** Tracking (`letter-spacing`) shifts every gap equally, whereas kerning (`font-kerning: normal`) adjusts specific letter pairs such as `AV`, `AY`, and `To`. Never set `font-kerning: none`.
- **Typographic color and variable weights:** The perceived darkness of a paragraph comes from stroke thickness plus internal and inter-line whitespace. When `400` looks slightly thin and `500` looks too dark on high-DPI screens, use a variable font intermediate weight (for example, `font-weight: 450` in `Inter Variable` with `line-height: 1.6` and `max-width: 640px`).

## 3. Paragraph typesetting and line breaking

### Controlling rag and runts

Browsers normally break lines with a greedy first-fit pass that never reconsiders earlier lines. That produces deep right-edge notches, staircase rags, or single short words stranded on the final line (runts). Note that CSS `widows` and `orphans` only govern page and multi-column breaks, not paragraph runts.

```css
/* Multi-line headings: even out line lengths automatically */
h1, h2, h3, .callout-title {
  text-wrap: balance;
}

/* Body paragraphs: reduce single-word runts at paragraph end */
p, li {
  text-wrap: pretty;
}
```

- **Landing-page headlines:** When rhetorical rhythm matters more than equal width, break by full sentence or phrase rather than letting `text-wrap: balance` split a clause mid-thought (for example, `"It works on my machine."` on line 1 and `"Ship it."` on line 2).
- **Justification hazard:** `text-align: justify` redistributes end-of-line space between words. On narrow columns without `hyphens: auto` (and a matching `<html lang="...">` attribute), a 4-word line stretches 3 spaces into distracting white rivers. Prefer left-aligned prose on the web, or pair justification with `hyphens: auto` or a paragraph-wide engine.
- **Non-breaking ties over `<br>`:** Replace hardcoded `<br>` inside fluid prose with `&nbsp;` (`\u00A0`) between words or values that must stay together (`128&nbsp;GB`, `24&nbsp;px`, `v2.4&nbsp;beta`).

### Paragraph-wide line-breaking engines (Good Rag and Justif)

Use a three-tier ladder so you do not add JS or build complexity to ordinary product screens while still having a clean path for editorial craft:

| Tier | Approach | Best fit | Trade-off |
| --- | --- | --- | --- |
| **1. Native CSS (default)** | `text-wrap: balance` on headings, `text-wrap: pretty` on paragraphs, `&nbsp;` on inseparable pairs | Apps, docs, dashboards, and dynamic user content | Zero JS overhead, though browsers still limit lookahead and never micro-adjust spacing |
| **2. Left-aligned whole-paragraph rag** | [Good Rag](https://goodrag.design/) (`npx good-rag@latest`, [Agent skill](https://goodrag.design/agent.md), InDesign `Auto Rag.jsx`, or PDF) | Editorial essays, marketing pages, and design systems with ragged-right copy | Jointly tunes line breaks, tracking (`±20/1000 em` default), and word spacing (`±20%` default) without altering words, either responsively or via precomputed breakpoints |
| **3. Justified Knuth–Plass layout** | [Justif](https://github.com/lyallcooper/justif) (`npm install justif` or drop-in `auto.js` progressive enhancement) | Long-form essays, books, and print-inspired justified columns | Evaluates the whole paragraph with TeX hyphenation (requires `lang`), optical margin protrusion, optional `wdth`/tracking nudges, and CJK *kinsoku* rules while keeping native `text-align: justify` as fallback |

**Adoption guardrails when using paragraph-wide engines:**

- **Good Rag (spacing ceilings and responsive breaks):** Keep adjustments inside `Near perfect` limits (`±20/1000 em` / `±0.02em` tracking, `±20%` / `~0.05em` word spacing) for product pages and captions, or tighten to `Natural` (`±10/1000 em`, `±10%`) for essays and letters. Apply one uniform spacing value per line and leave the final line unstretched. On fluid columns, rely on `text-wrap: pretty` and `&nbsp;` ties. On columns fixed at specific breakpoints, scope manual breaks to that breakpoint with `<br class="rag">` (keeping a normal space before it so words never fuse when hidden):

```css
p { text-wrap: pretty; }
br.rag { display: none; }
@media (min-width: 1024px) { br.rag { display: inline; } }
```

- **Good Rag Agent skill vs `$typography`:** Use `$typography` for system-level web, UI, and CJK-Latin typography audits, tokens, font loading, and static scanning. Use the standalone Good Rag skill ([setup guide](https://goodrag.design/agent.md), [SKILL.md](https://goodrag.design/SKILL.md)) when you want focused left-aligned rag refinement across Web, Figma, InDesign, or slides without changing copy or design tokens, or when applying settings pasted from the `npx good-rag@latest` local panel (`"Apply these Good Rag settings in this codebase"`). For static sites (such as Cuvii's notes), precomputing break points across target widths avoids runtime layout work, while dynamic or user-generated text stays on native CSS.
- **Justif:** Keep `text-align: justify` in CSS and set `<html lang="...">` so unsupported paragraphs (`display: flex`/`grid`, `contenteditable`, inline horizontal margins, mixed LTR/RTL) fall back gracefully. Because Justif renders cloned inline descendants while active, attach interactive listeners via event delegation on an ancestor rather than directly on inner links or spans, and note that Justif disables iOS Safari text inflation on enhanced paragraphs.

## 4. Typeface selection, pairings, and perceived size (`x-height`)

### UI legibility and alignment checks

1. **Disambiguation at `11px`–`13px`:** Render `"Il1 0O morning"` at the smallest UI token. Reject or configure (`font-feature-settings` / `cv*` stylistic alternates, such as Inter's disambiguated characters) fonts where `I`, `l`, and `1` look identical or `rn` fuses into `m`.
2. **Tabular numbers:** Enable `font-variant-numeric: tabular-nums` (`tabular-nums` in Tailwind) on counters, prices, timestamps, table columns, and diff stats (`+4 -2`) so digits align vertically without forcing the whole UI into monospace.
3. **Proportional vs duospace/quattrospace:** Pure monospace gives `i` and `m` equal width (`1 : 1`), which tires readers over long passages. Writing surfaces that want a technical feel without rigid grid monotony can use duospace (`m`/`w` at `1.5x`) or quattrospace (`m`/`w` at `1.5x`, `i`/`l` at `0.5x`, as in iA Writer Quattro).

### Tested typeface shortlist and pairings

Evaluate fonts inside full product screens rather than large foundry specimens. Strong starting points from Cuvii's notes:

- **Sans-serif (`ui` / `prose`):** `Inter` and `Geist` (dependable product UI baselines), `Söhne`, `Allo`, `PP Neue Montreal`, `Suisse Int'l`
- **Serif (`display` / editorial `prose`):** `Halant`, `Lora`, `Newsreader`, `Tiempos Text`, `PP Editorial New`, `Season Mix`, `ABC Arizona Serif`, `Signifier`
- **Monospace (code, shortcuts, versions):** `Berkeley Mono`, `Söhne Mono`, `Paper Mono`, `Operator Mono`, `MonoLisa`
- **Four balanced pairings:** `Halant + Inter`, `Lora + Geist`, `Newsreader + Allo` (editorial serif heading with clean sans body), and `Inter + Paper Mono` (UI/prose sans paired with optically stepped-down monospace).

### Matching perceived size across mixed typefaces

`font-size: 16px` sets the height of the font's em square, not its lowercase letters. Perceived size tracks `x-height`:

| Typeface | Em size | Approximate `x-height` | Ratio | Optical effect at `16px` |
| --- | --- | --- | --- | --- |
| Inter | `16px` | `8.7px` | ~`54%` | Large, open, UI-friendly |
| Atkinson Hyperlegible Next | `16px` | `7.9px` | ~`49%` | Medium-large |
| Halant | `16px` | `7.3px` | ~`46%` | Noticeably smaller alongside Inter |
| Newsreader | `16px` | `7.1px` | ~`44%` | Compact editorial serif |

**Inline code optical scaling and `font-size-adjust`:** A `16px` monospace span (`Paper Mono`, `Berkeley Mono`, `JetBrains Mono`) inside `16px` proportional prose looks oversized and dark because every character occupies a wide fixed cell. Step inline code down optically, or normalize `x-height` across mixed fonts with `font-size-adjust`:

```css
:not(pre) > code {
  font-family: var(--font-mono);
  font-size: 0.875em; /* 14px inside 16px prose */
  font-weight: 450;
}

/* Optional: normalize lowercase x-height across mixed or fallback faces */
.mixed-serif-quote {
  font-family: "Newsreader", Georgia, serif;
  font-size-adjust: ex-height 0.52;
}
```

## 5. Type scales for dense UI vs content sites

Default utility scales (`12px`, `14px`, `16px`, `18px`, `20px`) work for marketing and content pages but leave only two steps below `15px`. Dense desktop and web applications need finer steps at the small end, paired with role-specific `line-height` (such as Craft Agents' six `1px` steps from `11px` to `16px`, plus `20px` and `30px` headings):

| Token role | Size | Line-height | Typical UI usage |
| --- | --- | --- | --- |
| `ui-2xs` | `11px` | `16px` (`1.45`) | Keyboard shortcuts, compact badges, metadata timestamps |
| `ui-xs` | `12px` | `16px` (`1.33`) | Field labels, file paths, table headers, status pills |
| `ui-sm` | `13px` | `18px` (`1.38`) | Compact skimmable rows, tool-call logs, sidebar items |
| `ui-md` | `14px` | `20px` (`1.43`) | Panel titles, form controls, menu items |
| `ui-base` | `15px` | `24px` (`1.60`) | Primary multi-paragraph replies, issue descriptions |
| `ui-lg` | `16px` | `24px` (`1.50`) | Prominent card headers, spacious reading panes |
| `heading-sm` | `20px` | `26px` (`1.30`) | Settings page titles, dialog headers |
| `display-sm` | `30px` | `36px` (`1.20`) | Large serif editorial or welcome titles |

You do not need every `1px` slot in every product:

- **Practical four-step UI bootstrap:** Start a new interface with `11px`, `13px`, `14px`, and `15px`, then refine sizes and line heights once real copy is on screen.
- **Selective omission:** Linear uses `15px` as its regular size with `13px`, `12px`, and `11px` below it, skipping `14px` altogether.
- **Audit checks:** Flag **scale starvation** when a dense app crams labels, logs, and prose into `12px` and `14px` alone with identical leading, and flag **scale sprawl** when components invent arbitrary untracked pixel values (`11.5px`, `12.5px`, `17px`, `19px`) outside shared tokens.
