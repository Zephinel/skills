# Auditing skill wording and clarity

Use this reference when auditing, rewriting, or locking down a skill's wording, terminology, and user-facing strings.

It adapts plain-language principles (inspired by ASD-STE100 and `plain-wording`) to Agent Skills. Instructions execute reliably, and user-facing text stays clear and consistent.

## 1. Classify the three text surfaces first

Do not apply one flat rule set to every string inside a skill. Classify every file or block into one of three surfaces before auditing:

| Surface | Where it lives | Primary audience | Rigor level |
| --- | --- | --- | --- |
| **Discovery surface** | `SKILL.md` frontmatter (`description`, `argument-hint`), `agents/openai.yaml`, `When to Use` | Agent host router and user | High — concise, intent-first, explicit near-miss boundaries, `description` <= 1024 chars |
| **Instruction surface** | `SKILL.md` body, `references/*.md`, non-user-facing templates | Agent and skill maintainer | High on clarity and truth — one action per step, condition before action, no ambiguous modals, one word per concept, no vague directives |
| **User-facing surface** | Guided questions, option menus, CLI `--help`/usage/stderr messages in `scripts/`, fixed user-visible headings and notices in `assets/` or `SKILL.md` | End user | Strictest (full `plain-wording` UI level) — plain phrasing, no jargon or internal module names, exact option-label parity, edge-value and punctuation checks |

### Mandatory exemptions (do not rewrite blindly)

Leave these blocks untouched unless the user explicitly plans a fresh evaluation or asks to rewrite them:

- **Calibrated model-only prompts** that were empirically tuned against a model (such as judge rubrics or classifier prompts).
- **Negative trigger examples, "Before" comparison examples, and test fixtures** (such as `Should not trigger`, `evals/fixtures/`, or before/after tables demonstrating bad wording).
- **Verbatim third-party quotes, exact code identifiers, CLI flags, API field names, and error codes** referenced literally.

Mark calibrated or intentional exemptions inline with HTML comments (`<!-- skill-wording: ignore-next-line -->`, `<!-- skill-wording: ignore-start -->`, `<!-- skill-wording: ignore-end -->`) in Markdown, `# skill-wording: ...` comments in YAML/Python/shell scripts, or `excludeSections` and `allow` in a scanner config.

When you want the scanner to apply `user-facing` rules to Markdown sections (such as guided option menus or user-facing templates), wrap them with `<!-- skill-wording: surface=user-facing -->` and `<!-- skill-wording: surface=reset -->`.

## 2. Core wording standard

### A. Sentence craft and directive precision

Apply these rules to English prose across all three surfaces (and apply the language-independent counterparts to Chinese):

1. **One idea per sentence.** Do not join two independent clauses with `;` or a colon before a full statement. Split into two sentences, use `because` for a reason, or use parentheses `(...)` for a short qualifier.
2. **Short sentences.** Keep user-facing sentences around 20–25 words and ordinary English instruction sentences under ~30 words. Never delete essential conditions or limits just to hit a word count.
3. **Condition before action.** Write `When baseline comparison is requested, freeze a snapshot before editing.` rather than burying the condition at the end.
4. **Imperative verbs for procedures.** Start workflow steps with concrete verbs (`Resolve`, `Validate`, `Freeze`, `Report`).
5. **Present tense.** Prefer present tense (`runs`, `opens`, `blocks`) over `will` or `would` unless expressing a genuine future commitment.
6. **No ambiguous `may`.** Never use `may` because it blurs permission and probability. Use `can` for ability or permission, `must` for requirements, and `possibly` (or an explicit condition) for chance.
7. **No vague directives.** Replace generic filler (`handle errors appropriately`, `follow best practices`, `as appropriate`, `properly`, `etc.`) with concrete rules, defaults, or observable checks.
8. **Single plain verbs.** Avoid phrasal verbs, idioms, coined phrases, and garden-path participles (`overwrite` not `write over`, `return` not `go back`, `reappear` not `come back`, `review` not `go through`, `remove` not `take out`).
9. **Clear referents, actor boundaries, and no user-facing jargon.** Repeat nouns when several objects appear in one paragraph instead of leaving dangling pronouns (`it`, `them`, `this`). Name the real actor in instructions. In user-facing messages, keep internal machinery passive without naming internal modules. Distinguish skill settings from host app settings (`skill settings`, not bare `your settings`), and avoid jargon (`consent`, `configured`, `hostname`, `exempt`).

### B. One word for one thing (skill-wide terminology)

Build one vocabulary table for the target skill and enforce it across `SKILL.md`, `references/`, `agents/openai.yaml`, `assets/`, and `scripts/`:

- Pick one canonical term per domain concept. For example, always use `baseline` instead of mixing `old copy`, `reference copy`, and `prior version`. Always use `target root` instead of mixing `skill folder`, `target directory`, and `base path`.
- Keep option names, status values, and mode names verbatim wherever they appear (for example, `written`, `blocked`, `skipped`, or `单点修复`, `整技能升级`).
- Never gloss a canonical term with an inconsistent synonym in another file.
- For user-facing controls:
  - Setting rows show current state (`on` / `off`), not action labels that hide state.
  - Confirmation answers use `Yes` / `No` or concrete action verbs, not `on` / `off`.
  - Aligned labels use consistent noun phrases.

### C. Truth to behavior and cross-surface consistency

Check every claim against the actual files inside the target skill:

1. **No false absolutes.** Never write `always` or `never` when a flag, mode, or exception overrides it. State the real condition (`unless ...` or `除非……`).
2. **Exact path, script, flag, and option parity.** Every script path, subcommand, CLI option, JSON key, and guided-choice label named in `SKILL.md` or `references/` must match the actual file or script implementation verbatim.
3. **User-facing recovery over raw errors.** In scripts and user-facing templates, map raw OS errors (`ENOENT`, `EACCES`, raw tracebacks) to actionable plain instructions.
4. **Edge-value and punctuation rendering.** For parameterized user-facing strings in scripts or templates, verify:
   - counts `0`, `1`, `2`, `3+` (singular/plural agreement, `A, B and C` instead of `A and B and C`);
   - empty, missing, or invalid inputs (no dangling separators, slashes, or leading spaces);
   - conditional prefix flags (no orphaned `However, ...` when a prefix sentence is omitted);
   - composed punctuation (no `..`, `.).`, `!.`, `?.`, or Chinese `。）。`).

### D. Language boundary

- **Audit report language:** Match the user's request language while quoting inspected strings verbatim in the skill's own language.
- **English text:** Apply the full English sentence-craft rules and the bundled scanner (`scripts/audit-skill-wording.py`). Do not claim formal ASD-STE100 certification without checking the official standard and dictionary.
- **Chinese (or mixed Chinese/English) text:** Enforce one idea per sentence, short sentences, condition before action, one word per concept, and truthful conditions (`除非……`). Remove vague filler, match script and option labels verbatim, keep natural Chinese (avoid stiff `被……所……` and stacked `的` chains), and verify edge-value punctuation. Do not apply English word-count limits, English modal rules (`may`/`would`), or English phrasal-verb regexes to Chinese prose. Pass language-appropriate `disableRules`, `terminology`, and `extraRules` in a JSON config when needed.

## 3. Four-step audit and optimization workflow

Do not perform a shallow find-and-replace pass. Follow all four steps:

### Step 1 — Inventory surfaces and bootstrap a terminology table

List every text-bearing file in the target skill:

- Discovery: `SKILL.md` frontmatter, `agents/openai.yaml`
- Instructions: `SKILL.md` body, `references/*.md`
- User-facing: guided prompt options in `SKILL.md`, CLI usage/error strings in `scripts/` (including nested subdirectories), user-facing templates in `assets/`
- Exemptions: `evals/fixtures/`, calibrated judge/model prompts, negative examples, before/after tables

Extract the skill's recurring concepts, actors, states, and option labels into a working vocabulary table. If two competing terms exist for a core product concept and both look intentional, ask one concise question before renaming in bulk.

### Step 2 — Run the bundled scanner, then read aloud

Run the zero-dependency Python 3 scanner from the `skill-enhance` root to catch mechanical defects with exact file and line numbers:

```bash
python3 "<skill-enhance-dir>/scripts/audit-skill-wording.py" "<target-skill-dir>"
python3 "<skill-enhance-dir>/scripts/audit-skill-wording.py" \
  --config wording-audit.json \
  --max-words 30 \
  --user-facing-max-words 25 \
  --include-scripts \
  "<target-skill-dir>"
```

Use `--format json` for structured summaries and `--no-link-check` only when auditing isolated drafts outside their skill directory.

The scanner catches mechanical defects only. Read the touched sections aloud as both an executing agent and a non-author user to catch:

- ambiguous pronouns, hidden assumptions, and missing defaults;
- terminology drift across `SKILL.md`, `references/`, `agents/openai.yaml`, and `scripts/`;
- vague or untestable instructions;
- unnatural or translated phrasing;
- dead instructions or unused copy left behind after earlier edits.

### Step 3 — Verify cross-references and user-facing call sites

1. Verify that every relative Markdown link, referenced script path, CLI flag, JSON key, and guided option label matches the real implementation.
2. For any script or template emitting parameterized user-facing text, trace its call sites and check `0 / 1 / 2 / 3+`, missing values, boolean flags, and composed punctuation.

### Step 4 — Report, rewrite, lock down, and re-verify

1. **Rank findings by impact.** Put discovery ambiguity, high-frequency workflow rules, and user-facing strings first. Put rare secondary references last.
2. **Use a four-field report format** when presenting findings before or alongside edits:
   - exact `file:line` (or location);
   - current text verbatim;
   - rule broken;
   - suggested replacement.
3. **Label fix scope explicitly.** State whether the change is a **one-off rewrite** (editing wording only) or a **repeatable guard** (preventing the defect class from returning).
4. **Apply systematic guardrails (when in scope):**
   - Fix recurring script and template defects by construction. Use shared singular/plural and punctuation helpers, define option labels once across `SKILL.md` and scripts, and delete dead copy instead of stacking workarounds.
   - Before running slow test suites after renaming terms or prompts, grep existing skill tests and `evals/evals.json` assertions for old labels so tests fail fast rather than timing out.
   - Wire `scripts/audit-skill-wording.py` (with an optional skill-local JSON config) into existing skill tests or CI only when approved. Adding a wording check to existing tests does **not** install `eval_package` or `self_improve_package`.
5. **Re-verify completely.** Re-run `scripts/audit-skill-wording.py` plus all existing skill validation checks. Report checked surfaces, exempted blocks, resolved vs intentionally kept findings, and remaining uncertainty.

## 4. Before / after pairs for skills

<!-- skill-wording: ignore-start -->
| Surface | Before | After | Why |
| --- | --- | --- | --- |
| Discovery | `This skill may help you process CSV files and handle errors appropriately.` | `Analyze CSV and tabular files: compute summary statistics, clean columns, and build charts. Use when the user asks to inspect or transform tabular data.` | Removes ambiguous `may` and vague directive; front-loads user intent. |
| Instruction | `The baseline may be reused; do not overwrite it, as it would break comparison.` | `Normal runs reuse the frozen baseline. Do not overwrite it because overwriting invalidates comparison.` | Removes `may`, `;` chain, and `would`; uses present tense and `because`. |
| Instruction | `Handle errors appropriately and follow best practices when writing scripts.` | `Exit non-zero on failure, write structured data to stdout, and write diagnostics to stderr.` | Replaces vague filler with observable requirements. |
| Terminology | `SKILL.md` says `previous-version snapshot`, `references/` says `old copy`, script flag says `--baseline`. | Standardize on `baseline snapshot` (and CLI `--baseline`) across all files. | One word per concept removes mapping ambiguity. |
| User-facing (EN) | `Blocked by the skill-enhance guard extension: path can be written only inside root..` | `Write blocked. Choose a path inside the target skill root.` | Hides internal module name, removes `:` chain, fixes `can be written` and `..`. |
| User-facing (ZH) | `如果不确定范围，可以选一个；或者直接让我处理并顺便做一些优化等。` | `如果范围还不明确，请先选一项：单点修复，或整技能升级。` | 去掉分号串联与模糊的“一些优化等”，给出明确选项。 |
<!-- skill-wording: ignore-end -->

## 5. Scanner CLI, rule IDs, and sample config

### CLI behavior and defaults

- **Directory discovery:** Scans `.md` files and `agents/*.yaml` (`agents/*.yml`) by default. Pass `--include-scripts` to also scan non-test `.py` and `.sh` files anywhere under `scripts/` (including nested subdirectories). Explicit `.json` file paths are scanned as `user-facing`.
- **Default excluded directories:** `.git`, `node_modules`, `__pycache__`, `dist`, `build`, `evals`, `eval-workspace`, `memory`, and dot-prefixed directories.
- **Default surface mapping:** Frontmatter (`description`, `argument-hint`), `When to Use`, and `agents/*.yaml` map to `discovery`. Other Markdown lines map to `instruction` unless wrapped with `<!-- skill-wording: surface=user-facing -->` ... `<!-- skill-wording: surface=reset -->`. Script strings and explicit `.json` files map to `user-facing`.
- **Word-count checks:** Off by default. Enable with `--max-words N` (or config `maxWords`) and override user-facing prose with `--user-facing-max-words N` (or config `userFacingMaxWords`).
- **Link checks:** On by default for Markdown files. Pass `--no-link-check` to skip relative-link checks.
- **Exit codes:** `0` = 0 findings, `1` = findings detected, `2` = invalid arguments, invalid config, unreadable/non-UTF-8 file, or Python/JSON syntax error (diagnostics go to stderr).

### Built-in rule IDs

Use these IDs in `disableRules` when adapting for non-English skills or narrow workflows:

| Rule ID | Default surfaces | What it checks |
| --- | --- | --- |
| `modal-may` | all | Ambiguous `may` |
| `future-conditional` | all | `would` / `will` instead of present tense |
| `vague-directive` | all | Generic filler (such as `handle ... appropriately`, `follow best practices`, `适当处理`) |
| `phrasal-verb` | all | Phrasal verbs (such as `go back to`, `written over`, `go through`) |
| `coined-phrase` | all | Coined or unnatural phrases |
| `garden-path` | all | Garden-path constructions |
| `non-native` | all | Non-native collocations (such as `can be written`, `from nothing`) |
| `jargon` | `user-facing` | User-facing technical jargon (`consent`, `configured`, `hostname`, `exempt`) |
| `semicolon-chain` | all | Mid-sentence `;` or `；` joining statements |
| `double-punctuation` | all | `..`, `.).`, `!.`, `?.`, `。）。`, `。。` |
| `repeated-word` | all | Consecutive repeated English words |

Structural checks (`description-length`, `broken-relative-link`, and `long-sentence`) are controlled by frontmatter limits, `--no-link-check`, and `--max-words` / `--user-facing-max-words` (or config `maxWords` / `userFacingMaxWords`), not `disableRules`.

### Sample scanner config

Pass `--config wording-audit.json` to enforce skill-specific terminology, custom rules, allowlists, and exclusions without editing the shared script:

```json
{
  "terminology": [
    {
      "prefer": "baseline",
      "avoid": ["old copy", "prior copy", "reference version"]
    },
    {
      "prefer": "target root",
      "avoid": ["skill folder", "base dir"]
    }
  ],
  "extraRules": [
    {
      "id": "no-internal-guard-name",
      "name": "do not expose internal helper names in user-facing text",
      "pattern": "\\binternal guard extension\\b",
      "flags": "i",
      "surfaces": ["user-facing"]
    }
  ],
  "disableRules": [],
  "allow": [
    "May 2026"
  ],
  "excludeSections": [
    "Example Prompts",
    "Before / after pairs"
  ],
  "excludePaths": [
    "references/vendor/"
  ],
  "maxWords": 30,
  "userFacingMaxWords": 25
}
```
