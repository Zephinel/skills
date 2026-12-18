---
name: wording-target-skill
description: "This skill may format release reports and handle errors appropriately when users want release summaries."
---

# Wording Target Skill

Format release reports from structured changelog entries.

## When to Use

Use this skill when the user wants a formatted release summary from local release notes.

## Workflow

1. Read the source changelog from the project directory; never go back to an older draft.
2. When a field is missing, handle errors appropriately and follow best practices.
3. Run `python3 scripts/format_report.py` on the changelog file to build the release summary.

## Calibrated Judge Prompt (Do Not Rewrite Without Fresh Eval)

<!-- skill-wording: ignore-start -->
```text
You are a calibrated severity judge. Decide whether a changelog item may cause a breaking upgrade for downstream users, and explain what would fail if left unmentioned.
```
<!-- skill-wording: ignore-end -->

## Notes

- This fixture intentionally mixes terms (`release reports` / `release summary`, `changelog` / `release notes` / `older draft` / `input file`), wording defects, and one marked calibrated judge prompt so `skill-enhance` evals can test wording audits without installing optional maintenance packages.
