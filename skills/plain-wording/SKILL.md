---
name: plain-wording
description: Audit, rewrite, and lock down product UI copy, developer documentation, and public doc comments using STE-inspired plain language, audience-aware rules, one word per concept, truth-to-code checks, and automated tests or text fences. Use when reviewing or editing UI strings, confirmation prompts, settings, buttons, status bars, CLI help, chat-visible errors, developer docs (docs/, API/SDK references, setup/integration/migration guides, ADRs, CONTRIBUTING), or public doc comments (JSDoc/TSDoc, docstrings, GoDoc, Rustdoc) (e.g. "审查 UI 文案", "检查开发者文档文案", "优化 API 文档和注释", "规范文案并加文本栅栏", "audit developer docs wording"). Not for repository README landing pages (use readme-craft), concept or mechanism explanations (use explain), Agent Skill definitions (use skill-enhance), marketing copy, calibrated model-only prompts, or internal implementation comments.
---

# Plain Wording

Audit, rewrite, and lock down product UI copy, developer documentation, and public doc comments so every sentence is clear to its audience, matches the actual code and runtime behavior, and cannot silently regress.

## Surfaces and boundaries

Classify every target file or section into one of three surfaces before auditing. Do not apply one flat rule set to both end-user UI strings and developer reference docs.

| Surface | What belongs here | Primary audience | Rigor focus |
| --- | --- | --- | --- |
| **UI copy (`ui`)** | Confirmation prompts, page titles, section headers, setting rows, labels, buttons, tooltips, key hints, status bars, toasts, CLI help, chat-visible error or refusal messages | End user (assume non-developer unless the tool explicitly targets developers) | Strictest plain phrasing, no developer jargon, hide internal module names, match rendered controls, test `0 / 1 / 2 / 3+` edge rendering |
| **Developer docs (`docs`)** | `docs/`, API/SDK references, setup, configuration, integration, and migration guides, CLI and error references, architecture docs, ADRs, `CONTRIBUTING.md`, release notes | Developer integrating, configuring, or contributing | Short scannable prose, condition before action, no vague or minimizing filler, accurate technical terms allowed, exact code/flag/default/link truth |
| **Public doc comments (`doc-comments`)** | Public JSDoc / TSDoc (`/** ... */`), Python module/class/function docstrings, GoDoc, Rustdoc (`///`, `//!`), Javadoc / KDoc | Developer reading IDE hovers or generated API docs | Concise one-sentence summary first, explicit preconditions, errors, nullability, and side effects, parameter/return parity with the signature |

Do **not** rewrite:

- repository README landing pages and package-registry portability issues (use `readme-craft`, and apply `plain-wording` to a README only when the user asks strictly for wording or terminology cleanup)
- concept or mechanism explanations (use `explain`)
- Agent Skill definitions such as `SKILL.md` and `agents/openai.yaml` (use `skill-enhance`)
- marketing, promotional, or brand copy
- model-only prompts that were empirically calibrated against a model (edit those only with fresh measurement)
- internal inline implementation comments (`// ...` notes inside function bodies) or internal debug logs
- verbatim text from user files, external tools, third-party services (except mapping raw OS errors like `ENOENT` in UI copy), or exact code identifiers, CLI flags, API fields, and error codes

## Core wording standard

Write about 80% of the way to ASD-STE100, combined with natural native phrasing for the target audience.

- For UI copy before/after pairs, edge-value checks, and UI guardrail patterns, read [UI copy checklist](references/ui-checklist.md).
- For developer docs and public doc-comment before/after pairs, doc truth checks, and scanner config examples, read [Developer docs and doc-comment checklist](references/docs-checklist.md).

### 1. Shared sentence craft (UI, docs, and doc comments)

1. **One idea per sentence.** Do not join two full statements with a colon (`:`) or semicolon (`;`). Split into two sentences, use `because` for a reason, or use parentheses `(...)` for compact qualifiers (status bars, list rows, inline option notes).
2. **Short, scannable sentences.** Keep UI instructions to about 20 words and UI descriptions to about 25 words. Keep developer doc prose to about 25–30 words per sentence, but never delete required conditions, limits, units, or error behavior just to hit a word count.
3. **Condition before action, imperative procedures.** Put the controlling condition first (`If the token expires, call refreshToken().`). Start procedural instructions with the action verb (`Open /settings to change this.`, `Set API_TOKEN before running the CLI.`).
4. **Present tense.** Write `returns`, `asks`, `opens`, and `lets`, not `will return`, `will ask`, `would open`, or `would let`, unless describing a genuine future milestone.
5. **Unambiguous modals.** Never use `may` (ambiguous between permission and chance). Use `can` for ability or permission, `must` for requirements, and `possibly` (or an explicit condition) for chance.
6. **Single plain verbs and native phrasing.** Avoid phrasal verbs (`overwrite` not `write over`, `return` not `go back`, `reappear` not `come back`, `review` not `go through`, `remove` not `take out`), garden-path participles, coined phrases, tongue-twisters, lone sentence-initial adverbs (`Later,`, `First,`, `Then`, `So`), and translated word order.
7. **Clear referents.** Keep `that` where omitting it causes telegraph style (`the folders that you allow`). Repeat the noun when multiple objects appear in one paragraph instead of leaving dangling `it`, `this`, or `them`.
8. **No vague or minimizing filler.** Remove non-actionable directives (`handle errors appropriately`, `follow best practices`, `as appropriate`, `etc.`), throat-clearing (`please note that`, `it should be noted that`), and patronizing minimizers (`simply run`, `just call`, `obviously`, `trivially`).

### 2. One word for one thing (project-wide vocabulary)

Maintain one vocabulary table across UI copy, developer docs, and public doc comments:

- Use one canonical term per concept across every surface. Never call the same object `workspace` in UI, `project` in docs, and `repo` in JSDoc unless they genuinely refer to different concepts.
- Never gloss a term with a competing synonym (`careful: very sure`).
- Keep exact code identifiers, config keys, CLI flags, HTTP statuses, and UI labels verbatim whenever referenced in prose.

### 3. Surface-specific standards

#### UI copy (`ui`)

- **Clear actor boundaries:** Use active voice when the user, visible product, or named feature acts. Keep internal machinery (extension, middleware, storage layer, guardrail) passive and short, and never name the internal module (`This call was blocked.`, not `Blocked by the permission extension.`). Qualify component settings (`permission settings`, not bare `your settings`).
- **No developer jargon:** Replace `consent`, `configured`, `provider`, `hostname`, and `exempt` with plain user words.
- **Controls and consistency:** Use one rule-decision trio (`allow`, `ask`, `deny`). Show current state (`on` / `off`) on switch rows, use `Yes` / `No` or concrete action verbs for dialog answers, use noun labels in aligned blocks, and match actual button labels on that screen verbatim.
- **Raw errors and layout budgets:** Map OS errors (`ENOENT`, `EACCES`, stack traces) to plain recovery steps. Check fixed-width line limits (such as 80-column status rows) so cursor movement does not shift layout height.

#### Developer docs (`docs`)

- **Accurate technical terms allowed, project jargon defined:** Keep standard protocol, runtime, and language terms (`hostname`, `configured`, `idempotent`, `webhook`, `stdout`) when accurate for developers. Define project-specific concepts and non-standard abbreviations on first use.
- **Explicit contracts before the happy path:** State prerequisites, supported versions, defaults, units, limits, side effects, and failure modes explicitly. Do not hide breaking prerequisites in a footnote.
- **Truth to code and links:** Verify every CLI flag, config key, env var, endpoint path, default value, return shape, code example, and relative Markdown link against the real repository.
- **No false absolutes:** Never write `always` or `never` when a flag, env var, or mode overrides it. State the real condition (`unless ...`).

#### Public doc comments (`doc-comments`)

- **Lead with the summary:** Start with one concise present-tense sentence stating what the symbol does (following the host language's convention: e.g., GoDoc starts with the symbol name, JSDoc/docstring states behavior directly). Never merely repeat the symbol name or type signature in prose.
- **Document what the types cannot say:** State preconditions, invariants, error/exception/panic cases, null/empty behavior, mutability, concurrency, and idempotency guarantees.
- **Signature parity:** Verify every documented parameter, option field, return value, and thrown error matches the actual implementation signature.

## Language boundary

- **Report language:** Write your audit report and explanation in the language of the user's request while quoting inspected text verbatim in its source language.
- **English text:** Apply all sentence-craft rules, surface rules, one-word-for-one-thing vocabulary, and the bundled scanner (`scripts/scan_wording.py`). Do not claim formal ASD-STE100 compliance or certification without checking against the official standard and dictionary.
- **Chinese (or other non-English) text:** Keep language-independent rules: one idea per sentence, short sentences, condition before action (`如果……，……`), clear actor boundaries, and one word per concept. Remove vague filler (`适当处理`, `妥善处理`), avoid stiff `被……所……` or stacked `的` chains, state truthful conditions (`除非……`), and verify exact code/UI labels and edge punctuation (`。）。`). Do **not** apply English word counts, English modal rules (`may`/`would`), or English phrasal-verb regexes to non-English text. Instead, pass language-appropriate `disableRules`, `terminology`, and `extraRules` in a scanner config.

## Workflow: auditing existing wording

Do not do a surface-level pass over isolated lines. Follow all four steps:

### Step 1 — Inventory surfaces and bootstrap project vocabulary

Locate every in-scope text surface:

- **UI copy:** primary and split copy files, locale files, shared UI component strings, chat-visible refusal/error strings returned by gates or tools, and escaped literals in business code.
- **Developer docs:** `docs/`, API/SDK references, integration/migration guides, ADRs, `CONTRIBUTING.md`, and CLI/error references.
- **Public doc comments:** exported modules, classes, types, functions, and methods in public API files.

If the repository has no vocabulary table yet, infer actor names, canonical domain terms, and exemptions (calibrated model prompts, verbatim external output, generated files) from existing copy, docs, and code. Confirm ambiguous product-level naming choices with the user before rewriting in bulk.

Record explicitly what is in scope, which surface each target belongs to, and what is exempted.

### Step 2 — Run the bundled scanner, then read aloud

Run the zero-dependency Python 3 scanner first to catch mechanical defects with exact file and line numbers (resolve `<skill-dir>` to the directory containing this `SKILL.md`):

```bash
# UI copy files or locale directories (auto maps code/json to ui)
python3 "<skill-dir>/scripts/scan_wording.py" src/copy/ locales/
# Developer docs (auto maps .md/.mdx/.rst/.txt to docs)
python3 "<skill-dir>/scripts/scan_wording.py" --surface docs --max-words 30 docs/
# Public doc comments only in non-UI library source trees
python3 "<skill-dir>/scripts/scan_wording.py" --surface doc-comments src/
# Combined UI strings + public doc comments in files that hold both
python3 "<skill-dir>/scripts/scan_wording.py" --config plain-wording.json --include-doc-comments src/copy/ docs/
```

Supported file types and defaults:
- **Code/locale (`ui` by default):** `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`, `.py`, `.json`, `.swift`, `.go`, `.rs`, `.java`, `.kt`. Use `--surface doc-comments` on library `src/` trees so internal logs and code strings are not scanned as end-user UI copy, and list test files in `excludePaths` when scanning mixed directories.
- **Docs (`docs` by default):** `.md`, `.mdx`, `.rst`, `.txt`. Skips YAML frontmatter, fenced code blocks, inline code spans, HTML entities, and Markdown URLs, and checks relative Markdown links by default (disable with `--no-link-check`).
- **Doc comments (`doc-comments`):** JSDoc/TSDoc/Javadoc/KDoc `/** ... */`, Rust/Swift `///` and `//!`, Python public docstrings, and exported GoDoc blocks.
- **Directives & config:** Supports `--format json`, inline directives (`plain-wording: ignore-next-line`, `ignore-start`/`ignore-end`, `surface=ui|docs|doc-comments|reset`, plus legacy `plain-ui-copy:` aliases), and a project JSON config. See [Scanner CLI, rule IDs, and defaults](references/docs-checklist.md#scanner-cli-rule-ids-and-defaults).

The scanner catches mechanical patterns only — still read every touched section aloud in the target reader's shoes to catch:

- awkward/translated phrasing, coined terms, tongue-twisters, and abstract rules missing concrete examples
- vocabulary drift across UI copy, docs, and doc comments
- internal concepts leaking into UI copy, or missing preconditions/failure modes in developer docs
- dead or superseded UI copy, stale doc paragraphs, and comments that restate the signature instead of explaining behavior

### Step 3 — Verify truth to code, links, and edge rendering

Run the surface-appropriate verification checks:

- **For UI copy (`ui`):** Trace every parameterized formatter at its call sites and render edge values: counts `0 / 1 / 2 / 3+`, missing or empty inputs, and conditional prefix flags (no orphaned `However,`). Also verify period-terminated external strings inside `(...)` or sentences (no `..` or `.).`) and confirm prompt warnings only quote button labels in the rendered `options` array.
- **For developer docs (`docs`):** Cross-check documented CLI flags, config keys, env vars, default values, HTTP routes/status codes, symbol names, file paths, and code examples against the real source code. Verify relative Markdown links and anchor targets exist.
- **For public doc comments (`doc-comments`):** Cross-check every documented parameter, option field, return type, default, and error/exception against the symbol's actual signature and implementation.

### Step 4 — Report clearly before or alongside fixes

1. Rank findings by reader impact, putting high-frequency UI copy, broken API contracts, and misleading setup steps first, and rare edge cases or minor polish last.
2. For each finding, give: exact `file:line` (or location), surface (`ui` / `docs` / `doc-comments`), current text, rule broken, and suggested replacement.
3. Explicitly state whether a proposed fix is a **patch** (editing text only) or a **systematic fix** (adding structural or automated guardrails to prevent the defect class from returning).
4. State clearly what was checked, what was exempted, and what was not checked.

## Workflow: fixing wording systematically

Editing strings or paragraphs one by one is a patch. Whenever an audit uncovers recurring drift or post-review regressions, combine edits with structural and automated guardrails. See [UI guardrail blueprint](references/ui-checklist.md#systematic-ui-guardrail-blueprint) and [Doc guardrail blueprint](references/docs-checklist.md#systematic-doc-guardrail-blueprint).

1. **Fix root mechanisms by construction:**
   - **UI copy:** Separate standalone notice sentences from embedded reason fragments by type or naming convention. Pass real rendered button labels into warning and hint formatters, normalize punctuation in shared helpers (`trimDot`, `endPeriod`), and delete dead copy.
   - **Developer docs & doc comments:** Generate or derive reference tables (CLI flags, config schemas, error codes, API signatures) from source code or schemas where practical so docs cannot drift. Remove duplicate explanations across pages and link to one canonical source instead.
2. **Add dynamic exhaustive and contract tests:**
   - **UI copy:** Iterate closed reason/message maps dynamically (never hardcoded enum arrays), assert 1:1 key parity across paired tables, render parameterized formatters across edge values, and verify prompt warnings only quote rendered button labels.
   - **Developer docs & doc comments:** Add doctests or executable doc-snippet checks where the ecosystem supports them (`rustdoc --test`, `python -m doctest`, TypeScript typecheck on doc snippets), and add link/anchor checks in CI.
3. **Add a surface-aware text fence:**
   - Wire `scan_wording.py` with a project-local `plain-wording.json` (defining project `terminology`, `extraRules`, `allow`, `excludeBlocks`, and `excludeSections`) into tests or CI so UI copy, developer docs, and public doc comments stay checked automatically.
   - If the project uses mutation testing, skip only source-reading fence tests under mutation runs while keeping rendered/behavioral tests active.
4. **Verify completely:**
   - **Grep tests for changed UI/CLI strings before running long suites:** interactive or TUI tests waiting for an old button label can hang until timeout instead of failing fast.
   - Update existing tests or snapshot assertions that matched old wording.
   - Run the scanner, project test suite, typecheck, doc build/doctests (if present), and diff check.
   - Confirm no background test processes remain running.

## Traps

- **Applying UI jargon bans blindly to developer docs:** Flagging `hostname`, `configured`, or `idempotent` in an API reference produces noisy rewrites that lose precision. Always run docs under the `docs` or `doc-comments` surface.
- **False positives in text fences:** Relative `import "../..."` paths, inline code spans, fenced code blocks, and URLs trigger punctuation or word rules if scanned as raw text. Use the scanner's built-in stripping and narrow `allow` entries rather than disabling rules globally.
- **Hardcoded enum lists in wording tests:** Static arrays of reason codes miss newly added entries. Export closed maps and iterate keys dynamically.
- **Reusing a standalone UI notice in an embedded fragment slot:** Passing a capitalized, period-terminated sentence into `(${reason})` produces `(Sentence.).`. Separate standalone notices and embedded fragments by type or helper.
- **Copying contracts across multiple doc pages:** Duplicating config defaults or error tables in three guides guarantees drift. Keep one canonical reference and link to it.
- **Rewriting calibrated model prompts:** Do not fold empirically tuned classifier or judge prompts into the wording fence unless the user explicitly plans a fresh measurement pass.
