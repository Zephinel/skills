# Skills

Four reusable agent skills for explaining technical topics, auditing and locking down plain-language UI copy, drafting and optimizing repository READMEs, and improving existing skills.

| Skill | Purpose |
| --- | --- |
| [explain](skills/explain/SKILL.md) | Explain concepts, mechanisms, procedures, and differences with clear language and focused visuals. |
| [plain-ui-copy](skills/plain-ui-copy/SKILL.md) | Audit, rewrite, and systematically enforce plain-language UI copy with STE-inspired rules, call-site edge checks, and a zero-dependency scanner. |
| [readme-craft](skills/readme-craft/SKILL.md) | Draft, audit, and optimize repository READMEs as truthful, portable landing pages and indexes with visual review and anti-rot guards. |
| [skill-enhance](skills/skill-enhance/SKILL.md) | Improve an existing skill's triggers, scope, workflow, wording and terminology clarity, references, scripts, and evaluations. |

## Install

Install any of the skills with the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add Zephinel/skills --skill explain --skill plain-ui-copy --skill readme-craft --skill skill-enhance
```

To install all four globally for Codex without prompts:

```bash
npx skills add Zephinel/skills \
  --skill explain --skill plain-ui-copy --skill readme-craft --skill skill-enhance \
  --agent codex --global --yes
```

Update installed global copies:

```bash
npx skills update explain plain-ui-copy readme-craft skill-enhance --global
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

## plain-ui-copy

`plain-ui-copy` audits, rewrites, and locks down user-facing UI copy (prompts, settings pages, help lines, buttons, notices, status lines, CLI help, and chat-visible error/refusal messages). It applies ~80% ASD-STE100 principles, native phrasing, one word per concept, actor boundaries, call-site edge-value checks, and systematic tests or text fences so wording standards do not regress when new features land.

It includes a zero-dependency Python 3 scanner (`scripts/scan_copy.py`) supporting JS/TS, Python, JSON, and C-style source files with project-local config rules, narrow allowlists, and block exclusions.

```text
$plain-ui-copy Audit the user-facing copy files in this repo and rank issues by frequency.
$plain-ui-copy 审查这个扩展的所有用户提示文案，修正问题并加上文本栅栏测试。
$plain-ui-copy Run scan_copy.py on src/copy/ and check edge-value rendering for pluralization and punctuation.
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
    ├── plain-ui-copy/
    │   ├── SKILL.md
    │   ├── agents/
    │   ├── references/
    │   └── scripts/
    ├── readme-craft/
    │   ├── SKILL.md
    │   ├── agents/
    │   └── references/
    └── skill-enhance/
        ├── SKILL.md
        ├── agents/
        ├── assets/
        ├── evals/
        ├── references/
        └── scripts/
```

Each skill includes its own supporting resources. The example skills under `skill-enhance/evals/fixtures/` are test fixtures used by the regression suite.

## Development checks

Run all repository checks and skill test suites from the repository root with Bash and Python 3 available:

```bash
python3 scripts/check-repo.py
python3 skills/plain-ui-copy/scripts/test_scan_copy.py
bash skills/skill-enhance/scripts/test-all.sh
```

`check-repo.py` validates skill frontmatter, `agents/openai.yaml`, relative Markdown links, Python syntax, and strict JSON across all skills. `skill-enhance/scripts/test-all.sh` checks shell and Python syntax, wording-audit rules, JSON data, evaluation lifecycle, path safety, reference isolation, evidence handling, memory binding, and lock behavior. GitHub Actions runs these suites on Linux and macOS with Python 3.12.

To check skill discovery without installing anything:

```bash
npx skills add . --list
```

## License

[MIT](LICENSE).
