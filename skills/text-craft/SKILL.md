---
name: text-craft
description: Orchestrate end-to-end text craft for product UI, web pages, developer docs, and public doc comments by combining plain-wording (clarity, terminology, truth to code) and typography (visual hierarchy, spacing, line breaking, CJK-Latin typesetting, type scales, and web font loading) in a strict copy-first, typeset-second workflow. Use when asked to polish both wording and typography together, run a full text quality audit, improve UI copy plus layout/line breaks, or review bilingual pages from prose down to font loading (e.g. "一起优化文案和排版", "全面审查界面文案与文字排版", "文案排版一体化打磨", "audit copy and typography", "polish UI text and typesetting"). Not for wording-only checks (use plain-wording), styling-only typography work (use typography), README landing pages (use readme-craft), or single-paragraph rag-only micro-tuning (use good-rag).
---

# Text Craft

Combine **what text says** (`plain-wording`) with **how text renders** (`typography`) in a strict **copy-first, typeset-second** pipeline so every screen and document is clear, truthful to code, visually structured, and free of avoidable line-break or font-loading regressions.

## Companion architecture

`text-craft` is a thin orchestration layer that coordinates two specialist sibling skills without duplicating their rule tables or scanners:

- **Phase 1 — Copy (`plain-wording`):** sentence clarity, audience-aware plain phrasing, one word per concept, code/link/signature truth, `0 / 1 / 2 / 3+` edge rendering, and wording text fences.
- **Phase 2 — Typesetting (`typography`):** zoom-out hierarchy and proximity spacing, `ch`/`ic` measure, unitless leading and descender safety, tracking/kerning, paragraph rag and `text-wrap`, `x-height` and dense UI type scales, CJK-Latin mixed typesetting, and web font CLS calibration.
- **Optional micro-rag handoff (`good-rag`):** when static left-aligned editorial or landing paragraphs still show ragged notches after Phase 1 locks copy and Phase 2 sets CSS rules, hand off verbatim paragraph-edge tuning to `good-rag` (or `Justif` for justified prose).

If a companion skill is installed alongside `text-craft`, read its `SKILL.md` and run its scanner via `scripts/run_text_craft.py`. If only one companion skill is installed, run the available phase, apply the baseline checks in [Cross-surface routing and conflict guide](references/coordination-guide.md), and report clearly which companion scanner was unavailable.

## Modes

| Request | Mode | Output |
| --- | --- | --- |
| "Audit / check copy and typography" | **Audit** | Unified P0/P1/P2 report combining `[wording]` and `[typography]` findings, grouped by file and impact (no edits unless asked) |
| "Optimize / fix / polish copy and typography" | **Optimize** | Phase 1 copy edits and truth checks first -> Phase 2 typography, line-break, and font-loading edits second -> unified verification |

Write reports in the language of the user's request while quoting inspected copy, selectors, and code identifiers verbatim.

## Cross-surface routing matrix

Classify every target file before running checks so wording and typography rules apply only where each belongs:

| Target kind | `plain-wording` surface | `typography` surface | Primary focus |
| --- | --- | --- | --- |
| **Product UI components & copy** (`.tsx`, `.jsx`, `.vue`, `.svelte`, locale `.json`, UI copy `.ts`) | `ui` | `ui` | Plain end-user phrasing, `0 / 1 / 2 / 3+` edge values, `11px`–`16px` UI type scale, proximity grouping, `overflow: hidden` descender safety, `tabular-nums` |
| **Landing pages & hero blocks** | `ui` (clarity only, skip strict STE word caps on brand headlines) | `display` | Concise rhythm, clause-aware line breaks or `text-wrap: balance`, display leading (`1.05`–`1.25`), negative tracking, CJK trailing-punctuation optical centering |
| **Developer docs & long-form prose** (`docs/`, `.md`, `.mdx`, `.rst`, articles) | `docs` | `prose` | Truth to code/flags/links, condition-before-action prose, `45ch`–`65ch` / `35ic`–`45ic` measure, unitless leading, optically scaled inline code, CJK-Latin spacing |
| **Public doc comments** (`/** ... */`, docstrings, GoDoc, Rustdoc) | `doc-comments` | Skip (unless rendered in custom doc templates) | One-sentence behavior summary, preconditions/errors, parameter/return signature parity |
| **Stylesheets & font pipelines** (`.css`, `.scss`, Tailwind config, font loaders) | Skip | `auto` (`prose` / `ui` / `display`) | Font stack order, `@font-face` CLS fallbacks, `font-kerning`, heading proximity margins, scale coherence |

Do **not** expand scope into:

- repository README landing page architecture or package-registry portability (use `readme-craft`)
- concept or mechanism explanations with diagrams (use `explain`)
- Agent Skill definitions (use `skill-enhance`)
- calibrated model-only prompts, brand color redesigns, or layout architecture unrelated to text clarity and legibility

## Why copy runs before typesetting

Never tune line breaks, `white-space: nowrap` compound spans, `<br class="rag">`, optical punctuation offsets, or container widths before locking copy. Rewriting verbose phrasing changes line lengths by 20%–40% and invalidates every manual break. Always finish Phase 1 copy decisions before Phase 2 visual and line-break work.

For cross-boundary conflict resolution (copy trimming vs rag tuning, centered heading punctuation, CJK-Latin spacing deduplication, and UI counter budgets), read [Cross-surface routing and conflict guide](references/coordination-guide.md).

## Workflow

### Step 1 — Inventory targets and map surfaces

1. List in-scope copy files, templates, developer docs, doc comments, stylesheets, Tailwind configs, and font loaders.
2. Map each path using the Cross-surface routing matrix and record explicit exemptions (marketing taglines, calibrated model prompts, third-party verbatim strings, generated files).
3. Check whether the user allows rewriting wording or requires verbatim copy (if copy must stay verbatim, run Phase 1 in read-only audit mode or skip straight to `typography` / `good-rag`).

### Step 2 — Run the unified scanner orchestrator

Run `scripts/run_text_craft.py` (resolve `<skill-dir>` to the directory containing this `SKILL.md`) to invoke both companion scanners automatically, route files by supported extension, normalize file paths and severity (`P0` / `P1` / `P2`), and deduplicate repeated hits from overlapping targets:

```bash
# Scan mixed UI components, stylesheets, and docs in one pass
python3 "<skill-dir>/scripts/run_text_craft.py" src/ styles/ docs/
# Include public doc comments and enforce strict CJK-Latin spacing
python3 "<skill-dir>/scripts/run_text_craft.py" --include-doc-comments --strict-cjk-spacing src/ docs/
# Pass per-companion configs and emit unified JSON for CI
python3 "<skill-dir>/scripts/run_text_craft.py" \
  --wording-config plain-wording.json \
  --typography-config typography.json \
  --format json src/ styles/ docs/
```

See [Unified runner CLI and exit codes](references/coordination-guide.md#unified-runner-cli-and-exit-codes) for all flags, companion discovery paths, and `--allow-partial` handling.

### Step 3 — Execute Phase 1 (Wording & Truth)

Follow `plain-wording` on every in-scope `ui`, `docs`, and `doc-comments` target:

1. Read touched sections aloud in the reader's shoes to catch vocabulary drift, vague directives, jargon leaks in UI copy, and non-native phrasing.
2. Verify truth to code: exact CLI flags, config keys, env vars, defaults, relative links, signature parity, and rendered button labels.
3. Check parameterized UI formatters across `0 / 1 / 2 / 3+`, empty inputs, and punctuation boundaries (`..`, `.).`, `。）。`).
4. In **Optimize** mode, finalize and apply copy edits (and wording tests/fences when recurring drift appears) before moving to Step 4.

### Step 4 — Execute Phase 2 (Typography & Rendering)

Follow `typography` on the finalized copy, stylesheets, templates, and font pipeline:

1. Fix system tokens first: font stack order, `@font-face` CLS fallbacks (skipping manual duplication when `next/font` uses `adjustFontFallback: true`), shared type scale (`11px`–`16px` steps for dense UI), prose measure (`ch` / `ic`), and inline code scaling (`0.875em`–`0.92em`).
2. Apply cross-boundary refinements from [Cross-surface routing and conflict guide](references/coordination-guide.md): remove unnecessary trailing periods on centered headings, bind number–unit pairs with `&nbsp;`, enable `text-autospace: normal` or unify CJK-Latin spacing, and add `tabular-nums` to dynamic UI counters checked in Phase 1.
3. Verify rendered viewports (`375px`, `768px`, `1440px`) when preview tools are available for squint-test hierarchy, descender clipping (`paying`), ragged notches, and fixed CJK compound breaks. If no rendered preview is available, state clearly that findings rely on static inspection.

### Step 5 — Report and verify

1. **In Audit mode:** Present one unified table ordered **P0 -> P1 -> P2**, tagging each finding `[wording]`, `[typography]`, or `[cross-boundary]` with `file:line`, surface, visual/reader impact, and concrete fix. State which companion scanners ran and whether rendered viewports were checked.
2. **In Optimize mode:**
   - Grep existing tests for changed UI/CLI strings before running long interactive test suites.
   - Re-run `run_text_craft.py`, project unit/UI tests, typecheck, and build/doc checks.
   - Confirm no background dev server or test processes remain running.

## Traps

- **Typesetting before rewriting copy:** Fixing line breaks or adding CJK `nowrap` spans before trimming verbose wording forces you to redo every break after copy changes.
- **Forcing one strict rule across conflicting surfaces:** Running end-user UI jargon bans on developer API docs or forcing `16px` / `1.5` prose defaults onto dense sidebars and `48px` hero headlines creates noisy regressions.
- **Fixing a headline runt with tracking when cutting one filler word solves it cleanly:** On editable product copy, removing one redundant word often eliminates an orphan word without touching `letter-spacing`. Conversely, if the user requires verbatim copy, never alter words to fix a rag.
- **Misrouted files and split paths across raw scanners:** Running two raw scanners independently can scan `.css` files as raw prose, emit split paths for the same file, or repeat hits on overlapping targets. Use `run_text_craft.py` to route files by supported extension, normalize paths across scanners, and deduplicate repeated target hits while keeping distinct rules from both phases.
- **Installing `text-craft` without noticing missing companion scanners:** If a user installs only `text-craft` without `plain-wording` or `typography`, never report a silent `0 findings` pass. Surface missing companion scanners explicitly.
