# Cross-Surface Routing, Conflict Resolution, and Runner Guide

Read this reference when resolving trade-offs between copy edits (`plain-wording`) and visual typesetting (`typography`), running `scripts/run_text_craft.py`, or operating when one companion skill is not installed.

## 1. Cross-boundary conflict resolution

When copy and typography levers touch the same element, follow these tie-breakers:

| Situation | Copy lever (`plain-wording`) | Typography lever (`typography` / `good-rag`) | Resolution |
| --- | --- | --- | --- |
| **Single-word runt on a hero or card heading** | Trim one redundant filler word (`Start building your project now` -> `Start building now`) | Apply `text-wrap: balance` or break by complete clause | If copy is editable, tighten copy first, then apply `text-wrap: balance`. If copy must stay verbatim, use `text-wrap: balance` or `good-rag` only. |
| **Centered CJK heading ending with `。`** | Omit unnecessary terminal periods on short standalone headings | Apply `padding-inline-start: 0.5em` (single line) or `<span class="-mr-[0.5em]">。</span>` (multi-line) | Drop the trailing period when house style permits (cleaner copy and zero optical shift). Keep the optical offset only when the period is intentional. |
| **Dynamic UI counts and status rows (`0 / 1 / 2 / 3+`)** | Verify singular/plural copy, empty state, and fixed-width 80-col line budgets | Enable `tabular-nums`, check `line-height >= 1.25` on `overflow: hidden` badges, keep `128&nbsp;GB` bound | Verify wording edge values and descender/width clipping together in one pass so a wider plural string (`128 files`) never clips `g`/`y`/`p` or shifts columns. |
| **Double punctuation vs CJK spacing** | Flags `..`, `.).`, `。）。`, `。。` across copy and docs | Flags extra ASCII spaces next to full-width CJK punctuation (`， `, ` 。`) and inconsistent Han–Latin spacing | Run both passes via `run_text_craft.py`, fix double punctuation and terminology first, then normalize CJK-Latin spacing or enable `text-autospace: normal`. |
| **Long technical terms breaking narrow UI cards** | Replace verbose phrasing with shorter plain UI words (without inventing synonyms) | Keep `overflow-wrap: break-word` or widen column measure, and avoid over-wrapping dynamic CJK text with `nowrap` | Shorten the UI label first so cards breathe naturally instead of shrinking font size below `11px` or clipping labels. |

## 2. Unified severity mapping

`run_text_craft.py` normalizes findings from both companion scanners onto one shared priority scale:

| Priority | `[wording]` rules (`plain-wording`) | `[typography]` rules (`typography`) |
| --- | --- | --- |
| **P0** | `broken-relative-link` | `clipped-descender-risk` |
| **P1** | `modal-may`, `jargon`, `terminology`, `vague-directive`, `coined-phrase`, `garden-path`, `double-punctuation` | `fixed-px-line-height`, `uncalibrated-webfont`, `cjk-first-font-stack`, `negative-tracking-on-cjk`, `justify-without-hyphens`, `cjk-punct-extra-space`, `inconsistent-cjk-latin-spacing` |
| **P2** | `future-conditional`, `phrasal-verb`, `non-native`, `minimizing-filler`, `semicolon-chain`, `repeated-word`, `long-sentence`, custom extra rules | `disabled-font-kerning`, `symmetric-heading-margin`, `all-caps-no-tracking`, `display-heading-loose-leading`, `inline-code-unscaled`, `br-in-prose-paragraph`, `centered-cjk-trailing-punct`, `breakable-number-unit` |

## 3. Unified runner CLI and exit codes

Run `scripts/run_text_craft.py` to execute both companion scanners in one command:

```bash
python3 "<skill-dir>/scripts/run_text_craft.py" [options] <file_or_dir> [...]
```

### Companion scanner discovery order

Unless overridden with `--wording-scanner` or `--typography-scanner`, `run_text_craft.py` looks for `plain-wording/scripts/scan_wording.py` and `typography/scripts/scan_typography.py` in order:

1. Sibling directories next to `<skill-dir>` — checking the lexical (un-dereferenced) skill parent first so symlinked multi-source skill folders stay intact, then the resolved parent
2. `~/.agents/skills/<name>/scripts/`
3. `$CODEX_HOME/skills/<name>/scripts/` (defaults to `~/.codex/skills/<name>/scripts/`)
4. `~/.gemini/config/skills/<name>/scripts/`
5. `~/.claude/skills/<name>/scripts/`
6. `~/.cursor/skills/<name>/scripts/`

### CLI flags

| Flag | Purpose |
| --- | --- |
| `--only wording\|typography\|both` | Run only one phase or both phases (default: `both`) |
| `--wording-surface auto\|ui\|docs\|doc-comments` | Surface passed to `scan_wording.py` (default: `auto`) |
| `--typography-surface auto\|prose\|ui\|display` | Surface passed to `scan_typography.py` (default: `auto`) |
| `--include-doc-comments` | Also scan public JSDoc/TSDoc, docstrings, GoDoc, and Rustdoc comments in `scan_wording.py` |
| `--max-words N` | Pass sentence word-count ceiling to `scan_wording.py` |
| `--no-link-check` | Skip relative Markdown link checks in `scan_wording.py` |
| `--strict-cjk-spacing` | Enforce strict Han–Latin/digit spacing in `scan_typography.py` |
| `--check-markdown-units` | Check breakable number–unit pairs inside Markdown files |
| `--wording-config <path>` | JSON config file for `scan_wording.py` |
| `--typography-config <path>` | JSON config file for `scan_typography.py` |
| `--wording-scanner <path>` | Explicit path to `scan_wording.py` |
| `--typography-scanner <path>` | Explicit path to `scan_typography.py` |
| `--allow-partial` | Continue with exit code `0`/`1` when one companion scanner is missing instead of failing with exit code `2` |
| `--format text\|json` | Output unified human-readable report (default) or structured JSON |

### File routing and exit codes

- **Automatic extension routing:** When explicit file paths are passed, `run_text_craft.py` routes code/locale/doc files to `scan_wording.py` and stylesheet/template/Markdown files to `scan_typography.py` so `.css` files are never scanned as raw prose and `.py`/`.json` files do not trigger empty typography noise. Directories pass through to both scanners (which filter by their own supported extensions).
- **Exit codes:**
  - `0`: All active scanners completed with 0 findings.
  - `1`: One or more findings were detected.
  - `2`: Invalid arguments, missing target path, scanner runtime failure, or a required companion scanner is missing (pass `--allow-partial` if you intentionally run with only one companion installed).

## 4. Fallback checklist when a companion skill is missing

If `plain-wording` or `typography` is not installed locally, state the missing companion explicitly in the audit report and still cover the highest-impact manual checks before recommending installation (`npx skills add Zephinel/skills --skill plain-wording --skill typography`):

- **If `plain-wording` is missing:** Check present tense, no ambiguous `may`, no developer jargon (`configured`, `hostname`, `provider`, `consent`) in end-user UI copy, one canonical term per concept, `0 / 1 / 2 / 3+` edge rendering, and verified code/flag/link truth.
- **If `typography` is missing:** Check heading proximity (`margin-top` wider than `margin-bottom`), `45ch`–`65ch` / `35ic`–`45ic` prose measure, unitless `line-height` with no `overflow: hidden` descender clipping, Latin-before-CJK font stacks, `size-adjust` CLS fallbacks on non-`optional` web fonts, and CJK-Latin spacing consistency.
