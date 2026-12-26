# Skills

Eight reusable agent skills for explaining technical topics, handing off an unfinished task to a new session, orchestrating worker sessions, auditing and locking down plain-language UI copy, developer docs, and public doc comments, drafting and optimizing repository READMEs, improving existing skills, orchestrating copy and typography together, and auditing and optimizing web, product UI, and mixed Chinese-English typography.

| Skill | Purpose |
| --- | --- |
| [explain](skills/explain/SKILL.md) | Explain concepts, mechanisms, procedures, and differences with clear language and focused visuals. |
| [handoff](skills/handoff/SKILL.md) | Write a persistent handoff note for an unfinished task and continue it in a new interactive session of the same agent. |
| [orchestrate](skills/orchestrate/SKILL.md) | Run one session as an orchestrator that splits a job into tasks, launches worker sessions or subagents, and supervises, reviews, and integrates results. |
| [plain-wording](skills/plain-wording/SKILL.md) | Audit, rewrite, and systematically enforce plain-language UI copy, developer docs, and public doc comments with STE-inspired rules and a zero-dependency scanner. |
| [readme-craft](skills/readme-craft/SKILL.md) | Draft, audit, and optimize repository READMEs as truthful, portable landing pages and indexes with visual review and anti-rot guards. |
| [skill-enhance](skills/skill-enhance/SKILL.md) | Improve an existing skill's triggers, scope, workflow, wording and terminology clarity, references, scripts, and evaluations. |
| [text-craft](skills/text-craft/SKILL.md) | Orchestrate `plain-wording` and `typography` in a copy-first, typeset-second workflow with unified severity scanning across UI copy, docs, templates, and stylesheets. |
| [typography](skills/typography/SKILL.md) | Audit and optimize web, product UI, and mixed Chinese-English typography across CSS, Tailwind, templates, and web font loading with a zero-dependency scanner. |

## Install

Install any of the skills with the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add Zephinel/skills --skill explain --skill handoff --skill orchestrate --skill plain-wording --skill readme-craft --skill skill-enhance --skill text-craft --skill typography
```

To install all eight globally for Codex without prompts:

```bash
npx skills add Zephinel/skills \
  --skill explain --skill handoff --skill orchestrate --skill plain-wording --skill readme-craft --skill skill-enhance --skill text-craft --skill typography \
  --agent codex --global --yes
```

Update installed global copies:

```bash
npx skills update explain handoff orchestrate plain-wording readme-craft skill-enhance text-craft typography --global
```

## explain

`explain` combines ASD-STE100-inspired writing principles with the smallest useful visual. It can use prose, pseudocode, call trees, component trees, file trees, Mermaid diagrams, diffs, or a focused HTML page.

The response follows the language of your request unless you explicitly choose another language. Code identifiers and UI labels keep their original spelling. The skill applies selected clarity principles; formal ASD-STE100 compliance requires the applicable rules, dictionary, and verification.

Example prompts using Codex's `$skill-name` syntax:

```text
$explain Explain why a cache can return stale data. Use a small diagram.
$explain Compare these two implementations and show the change as a diff.
$explain Explain this deployment procedure in Chinese.
```

## handoff

`handoff` moves an unfinished task to a new interactive session of the same agent, mainly when the remaining context is too small to finish it. It writes a persistent handoff note (defaulting to `~/.local/state/handoffs/` outside the repository, avoiding `/tmp`) covering the request, decisions, verified state, ruled-out attempts, and next steps, then starts the new session with that note as its first prompt.

It contains no per-app commands. The agent identifies whether it runs as a TUI in a terminal app or in a GUI such as a desktop app, probes within a small context budget for how that environment opens a session, preserves safe settings, and reports whether the new session is running, waiting on a prompt, or launched without read-back verification. If it finds no working launch method, it gives you the handoff file and the exact steps to start the session yourself.

```text
$handoff Continue this task in a new session.
$handoff 上下文快用完了，交接到新窗格继续。
```

## orchestrate

`orchestrate` runs the current session as a coordinator. It agrees on a task plan with you, writes persistent state and per-task briefs outside the repository (`~/.local/state/orchestrate/`, avoiding `/tmp`), and launches worker sessions sized to the task split (defaulting to two or three concurrent workers, running additional tasks in waves unless you ask for higher concurrency). It supervises progress, isolates parallel writers in separate working copies, verifies diffs and checks before accepting, and integrates results one task at a time.

It prefers interactive sessions you can see and control, and uses subagents when you ask for them, for short read-only tasks, or when the environment cannot open sessions. Like `handoff`, it contains no per-app commands, discovers how the current app opens and controls sessions, and preserves safe permissions.

```text
$orchestrate Split this migration into tasks and run each one in its own session.
$orchestrate 你来做调度，每个任务开一个新 session 实现，你负责监督和验收。
```

## plain-wording

`plain-wording` audits, rewrites, and locks down product UI copy, developer documentation (`docs/`, API/SDK references, setup/integration/migration guides, ADRs, `CONTRIBUTING.md`), and public doc comments (JSDoc/TSDoc, docstrings, GoDoc, Rustdoc). It classifies targets into audience-aware surfaces (`ui`, `docs`, `doc-comments`), applies ~80% ASD-STE100 principles, one word per concept, code/link truth checks, UI edge-value checks, and systematic tests or text fences.

It includes a zero-dependency Python 3 scanner (`scripts/scan_wording.py`) supporting JS/TS, Python, JSON, C-style source files, Markdown/MDX/RST docs, and public doc comments with project terminology maps, surface-specific word limits, relative Markdown link checks, narrow allowlists, and block/section exclusions.

```text
$plain-wording Audit the user-facing copy files in this repo and rank issues by frequency.
$plain-wording 审查 docs/ 下的开发者文档和公开 JSDoc 注释，核对参数和链接真实性并修复问题。
$plain-wording Run scan_wording.py on docs/ and --surface doc-comments on src/, then add a wording text fence.
```

## readme-craft

`readme-craft` drafts, audits, localizes, and optimizes repository README files as concise landing pages and indexes for users, developers, contributors, and AI coding agents. It enforces truth to repository reality (separating published stable releases from unreleased `main` features), cross-registry portability (GitHub, npm, PyPI, plugin stores), multi-language creation and parity, visual screenshot auditing, and lightweight anti-rot guards.

```text
$readme-craft Audit this repo's README, screenshots, and links, and list issues by priority.
$readme-craft 为这个仓库起草一份简洁的 README，先展示核心效果，再给安装和本地开发步骤。
$readme-craft Add a README.zh.md matching README.md with localized anchors, UI labels, and language switchers.
```

## skill-enhance

`skill-enhance` improves a skill that already exists. It handles focused fixes or whole-skill upgrades while preserving the skill's intended scope. It also audits wording, terminology, and user-facing script strings with a zero-dependency scanner (`scripts/audit-skill-wording.py`).

Optional maintenance capabilities require explicit approval:

- An eval package adds acceptance checks and, when requested, comparison with a frozen previous version.
- A self-improve package records evidence inside the target skill and requires the eval package. The user controls acceptance of proposed changes.

Ordinary improvements do not install either package by default. Automated Stage 3 evaluations support Linux and macOS. On Windows, use WSL or another compatible Unix environment.

```text
$skill-enhance Improve the description in ./skills/report-writer so it triggers on the right requests.
$skill-enhance Review all of ./skills/report-writer. Improve its workflow without adding eval or self-improve packages.
$skill-enhance Add acceptance evals to ./skills/report-writer and compare against a frozen copy of its current version.
```

## text-craft

`text-craft` is a thin orchestration skill that combines `plain-wording` and `typography` in a strict **copy-first, typeset-second** pipeline without duplicating their rule sets or scanners. It maps mixed targets across wording (`ui`, `docs`, `doc-comments`) and typography (`prose`, `ui`, `display`) surfaces, resolves cross-boundary trade-offs (copy trimming vs line-break tuning, centered heading punctuation, dynamic `0 / 1 / 2 / 3+` counters with `tabular-nums`, and CJK-Latin spacing), and hands off optional verbatim left-aligned rag polish to `good-rag`.

It includes a zero-dependency Python 3 runner (`scripts/run_text_craft.py`) that discovers both companion scanners automatically, routes explicit files by supported extension, normalizes findings onto one `P0` / `P1` / `P2` priority scale, and reports missing companion scanners explicitly.

```text
$text-craft Audit both UI copy and typography across src/, styles/, and docs/, ranked P0 to P2.
$text-craft 一起优化这个页面的中英文文案和文字排版，先改文案再调行宽、断行和中英混排。
$text-craft Run run_text_craft.py --include-doc-comments --strict-cjk-spacing on src/ and docs/.
```

## typography

`typography` audits and optimizes web, product UI, and mixed Chinese-English (CJK-Latin) typography across `prose`, `ui`, and `display` surfaces. It checks visual hierarchy and proximity ratios, font-relative column measure (`ch` and `ic`), unitless line-height and descender clipping, size-tuned tracking, kerning, and typographic color, paragraph line breaking (`text-wrap: balance` / `pretty`, non-breaking ties), typeface selection, font pairing, perceived `x-height`, and inline code optical scaling, fine-grained `11px`–`16px` UI type scales, CJK-Latin mixed typesetting (`text-autospace`, optical centering for full-width punctuation, compound word-break protection), and web font CLS mitigation (`size-adjust`, subsetting, `unicode-range` leak guards).

It includes a zero-dependency Python 3 scanner (`scripts/scan_typography.py`) for CSS/SCSS, HTML/JSX/TSX/Vue/Svelte/Astro templates, and Markdown prose with inline suppression comments and JSON configuration.

```text
$typography Audit the typography, type scale, and web font loading across src/ and styles/.
$typography 检查这个项目的中英混排、行宽行高和标题断行，修复发现的问题。
$typography Run scan_typography.py --strict-cjk-spacing on src/ and fix descender clipping and CLS font fallbacks.
```

## Repository layout

```text
.
├── LICENSE
├── README.md
├── .github/workflows/
│   ├── repo-checks.yml
│   └── skill-enhance-checks.yml
├── scripts/
│   └── check-repo.py
└── skills/
    ├── explain/
    │   ├── SKILL.md
    │   ├── agents/
    │   └── references/
    ├── handoff/
    │   ├── SKILL.md
    │   └── agents/
    ├── orchestrate/
    │   ├── SKILL.md
    │   └── agents/
    ├── plain-wording/
    │   ├── SKILL.md
    │   ├── agents/
    │   ├── references/
    │   └── scripts/
    ├── readme-craft/
    │   ├── SKILL.md
    │   ├── agents/
    │   └── references/
    ├── skill-enhance/
    │   ├── SKILL.md
    │   ├── agents/
    │   ├── assets/
    │   ├── evals/
    │   ├── references/
    │   └── scripts/
    ├── text-craft/
    │   ├── SKILL.md
    │   ├── agents/
    │   ├── references/
    │   └── scripts/
    └── typography/
        ├── SKILL.md
        ├── agents/
        ├── references/
        └── scripts/
```

Each skill includes its own supporting resources. The example skills under `skill-enhance/evals/fixtures/` are test fixtures used by the regression suite.

## Development checks

Run all repository checks and skill test suites from the repository root with Bash and Python 3 available:

```bash
python3 scripts/check-repo.py
python3 skills/plain-wording/scripts/test_scan_wording.py
python3 skills/text-craft/scripts/test_run_text_craft.py
python3 skills/typography/scripts/test_scan_typography.py
bash skills/skill-enhance/scripts/test-all.sh
```

`check-repo.py` validates skill frontmatter, `agents/openai.yaml`, relative Markdown links, Python syntax, and strict JSON across all skills. `skill-enhance/scripts/test-all.sh` checks shell and Python syntax, wording-audit rules, JSON data, evaluation lifecycle, path safety, reference isolation, evidence handling, memory binding, and lock behavior. GitHub Actions runs these suites on Linux and macOS with Python 3.12.

To check skill discovery without installing anything:

```bash
npx skills add . --list
```

## License

[MIT](LICENSE).
