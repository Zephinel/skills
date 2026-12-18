#!/usr/bin/env bash
set -euo pipefail

SKILL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
SCANNER="$SKILL_ROOT/scripts/audit-skill-wording.py"

python3 - "$SCANNER" "$SKILL_ROOT" <<'PY'
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCANNER_PATH = Path(sys.argv[1])
SKILL_ROOT = Path(sys.argv[2])

SPEC = importlib.util.spec_from_file_location("audit_skill_wording", SCANNER_PATH)
assert SPEC is not None and SPEC.loader is not None
MOD = importlib.util.module_from_spec(SPEC)
sys.modules["audit_skill_wording"] = MOD
SPEC.loader.exec_module(MOD)


class AuditSkillWordingTests(unittest.TestCase):
    def write(self, root: Path, rel: str, content: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCANNER_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_markdown_surfaces_links_fences_tables_and_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "references/my guide.md", "# Guide\n\nClean text.\n")
            self.write(root, "references/spec(v2).md", "# Spec\n\nClean text.\n")
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "name: demo-skill",
                    'description: "This skill may analyze logs and handle errors appropriately."',
                    "---",
                    "",
                    "# Demo Skill",
                    "",
                    "## When to Use",
                    "",
                    "Use this skill when logs may need analysis.",
                    "",
                    "## See [heading missing](./references/missing-heading.md)",
                    "",
                    '1. Read [spaced](<./references/my guide.md> "Guide (v2)") and [parens](./references/spec(v2).md?raw=1#top).',
                    "2. Follow [missing](./references/missing.md) and [missing parens](./references/missing(v2).md) and [abs](/etc/hosts) and [escape](../../outside.md).",
                    "3. Inline ``may `will` ; ..`` and `python3 scripts/may.py --opt a;b ../path` stay clean.",
                    "4. The tool will overwrite old files; do not go back to defaults.",
                    "5. Indented fenced block inside list item:",
                    "",
                    "    ```bash",
                    '    # This will fail',
                    '    echo "This may fail; [x](./missing-in-list-fence.md)"',
                    "    ```",
                    "",
                    "<!--",
                    "Multi-line HTML comment may say would; and [ignored](./missing-in-comment.md).",
                    "-->",
                    "",
                    "| Col A | Col B |",
                    "| --- | --- |",
                    "| `` ``` `` | `may | will` stays safe inside code |",
                    "",
                    "<!-- skill-wording: surface=user-facing -->",
                    "The hostname is not configured.",
                    "<!-- skill-wording: surface=reset -->",
                    "",
                    "````markdown",
                    "```python",
                    "# Nested fence must not close the outer fence early.",
                    "```",
                    "This line inside outer fence may say would; still skipped.",
                    "````",
                    "",
                    "<!-- skill-wording: ignore-start -->",
                    "Ignored [broken](./missing-ignored.md) and may.",
                    "<!-- skill-wording: ignore-end -->",
                ]),
            )
            findings, files_scanned = MOD.audit_targets([str(root)])
            self.assertEqual(files_scanned, 3)
            triples = [(Path(f.file).name, f.surface, f.rule_id) for f in findings]
            self.assertIn(("SKILL.md", "discovery", "modal-may"), triples)
            self.assertIn(("SKILL.md", "discovery", "vague-directive"), triples)
            self.assertTrue(any(f.line == 10 and f.surface == "discovery" and f.rule_id == "modal-may" for f in findings))
            self.assertTrue(any(f.line == 12 and f.rule_id == "broken-relative-link" for f in findings))
            # Valid angle-bracketed link with parenthesized title and balanced-paren link pass.
            self.assertFalse(any(f.line == 14 for f in findings))
            line15_links = [f for f in findings if f.line == 15 and f.rule_id == "broken-relative-link"]
            self.assertEqual(len(line15_links), 4)
            self.assertFalse(any(f.line == 16 for f in findings))
            self.assertIn(("SKILL.md", "instruction", "future-conditional"), triples)
            self.assertIn(("SKILL.md", "instruction", "semicolon-chain"), triples)
            self.assertIn(("SKILL.md", "instruction", "phrasal-verb"), triples)
            # Indented fenced code block inside list item stays clean.
            self.assertFalse(any(f.line in (20, 21, 22, 23) for f in findings))
            # Multi-line HTML comment skipped.
            self.assertFalse(any(f.line in (25, 26, 27) for f in findings))
            # Exact-length backtick spans in table do not desync or split inside code.
            self.assertFalse(any(f.line in (29, 30, 31) for f in findings))
            # Explicit surface=user-facing triggers jargon rule in Markdown.
            self.assertTrue(any(f.line == 34 and f.surface == "user-facing" and f.rule_id == "jargon" for f in findings))
            # Outer nested fence and ignore block (including broken link) skipped.
            self.assertFalse(any(f.line >= 37 for f in findings))
            lines = [f.line for f in findings if Path(f.file).name == "SKILL.md"]
            self.assertEqual(lines, sorted(lines))

    def test_backtick_exact_length_escapes_and_prose_between_backticked_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "name: demo",
                    'description: "Clean summary."',
                    "---",
                    "",
                    "# Demo",
                    "",
                    "Place `<!-- skill-wording: ignore-start -->` before lines that may fail and `<!-- skill-wording: ignore-end -->` after them.",
                    "Open a fence with `` ``` `` and `<!-- skill-wording: ignore-start -->`.",
                    "This line after double-backtick fence mention may fail.",
                    r"Escape \` before `<!-- skill-wording: ignore-start -->`.",
                    "This line after escaped backtick may fail.",
                    "Open with `` ``` `` and see [broken](./missing-after-ticks.md) or `foo`.",
                    "[![Build Status](../assets/missing.svg)](./SKILL.md)",
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)])
            caught = {(f.line, f.rule_id) for f in findings}
            self.assertIn((8, "modal-may"), caught)
            self.assertIn((10, "modal-may"), caught)
            self.assertIn((12, "modal-may"), caught)
            self.assertIn((13, "broken-relative-link"), caught)
            # Nested badge image checks inner link without leaking '../' into double-punctuation.
            self.assertIn((14, "broken-relative-link"), caught)
            self.assertNotIn((14, "double-punctuation"), caught)

    def test_inline_ignore_mentions_in_scripts_do_not_blind_scanner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "SKILL.md", "---\nname: demo\ndescription: \"Clean.\"\n---\n\n# Demo\n")
            self.write(
                root,
                "scripts/helper.py",
                "\n".join([
                    'DOC_HINT = "Use skill-wording: ignore-start in comments."',
                    'ERR = "This call may fail."',
                ]),
            )
            self.write(
                root,
                "scripts/helper.sh",
                "\n".join([
                    "#!/usr/bin/env bash",
                    'echo "Use skill-wording: ignore-start in comments."',
                    'echo "This script may fail." >&2',
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)], include_scripts=True)
            caught = {(Path(f.file).name, f.line, f.rule_id) for f in findings}
            self.assertIn(("helper.py", 2, "modal-may"), caught)
            self.assertIn(("helper.sh", 3, "modal-may"), caught)

    def test_placeholders_and_long_sentence_readability(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "name: demo",
                    'description: "Clean summary."',
                    "---",
                    "",
                    "# Demo",
                    "",
                    "Pass `--foo` `--bar` to the script.",
                    "Read the code `main.py` first.",
                    "Run `--alpha` then `--beta` then `--gamma` with extra words to exceed eight.",
                    "Use `a0` `a1` `a2` `a3` `a4` `a5` `a6` `a7` `a8` `a9` `a10` safely.",
                ]),
            )
            self.write(
                root,
                "scripts/run.py",
                "\n".join([
                    'def fmt(a: str, b: str) -> str:',
                    '    return f"Copied {a} {b}."',
                    'def set_var(name: str) -> str:',
                    '    return f"Set var {name} now."',
                ]),
            )
            self.write(
                root,
                "scripts/run.sh",
                "\n".join([
                    "#!/usr/bin/env bash",
                    'echo "Copied $src $dst to target."',
                    'echo "Set var ${name:-default} now."',
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)], include_scripts=True)
            self.assertEqual(findings, [])

            # Long-sentence output restores 11+ code spans accurately (no CODE1->CODE10 prefix corruption).
            long_findings, _ = MOD.audit_targets([str(root)], max_words=8)
            self.assertEqual(len(long_findings), 2)
            self.assertIn("`--alpha`", long_findings[0].text)
            self.assertNotIn("CODE0", long_findings[0].text)
            self.assertIn("`a10`", long_findings[1].text)
            self.assertNotIn("`a1`0", long_findings[1].text)

    def test_isolated_terminology_boundaries_exclude_sections_and_allow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "name: demo",
                    'description: "Audit May 2026 rules."',
                    "---",
                    "",
                    "# Demo",
                    "",
                    "## Example Prompts",
                    "### Example Prompts (Bad)",
                    "This bad prompt may fail.",
                    "### Another Subsection",
                    "This sibling inside Example Prompts may also fail and stays excluded.",
                    "",
                    "## Real Rules",
                    "Reuse v1.00 and --old-flag-v2 and foo--old-flag and ---old-flag safely.",
                    "Flag v1.0 here.",
                    "Flag --old-flag here.",
                    "Keep old words bold and avoid duplicate the May 2026 the check.",
                    "Safe lowercase legacy stays clean.",
                    "Bad uppercase Legacy fails here.",
                ]),
            )
            config = {
                "excludeSections": ["Example Prompts"],
                "allow": ["May 2026"],
                "terminology": [
                    {"prefer": "v2", "avoid": ["v1.0", "--old-flag"]},
                    {"prefer": "previous", "avoid": ["Legacy"], "caseSensitive": True},
                ],
            }
            findings, _ = MOD.audit_targets([str(root)], config=config)
            by_line = {f.line for f in findings}
            # Excluded section and ALL safe lines (15, 18, 19) must produce 0 findings.
            self.assertEqual(by_line, {16, 17, 20})

    def test_yaml_multiline_plain_quoted_comments_and_apostrophes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "# skill-wording: ignore-start",
                    "name: demo",
                    "# skill-wording: ignore-end",
                    "description: User's summary # may ignore",
                    "# skill-wording: ignore-next-line",
                    "argument-hint: This ignored hint may fail.",
                    "---",
                    "",
                    "# Demo",
                    "",
                    "Clean body.",
                ]),
            )
            self.write(
                root,
                "agents/openai.yaml",
                "\n".join([
                    "interface:",
                    '  display_name: "demo"',
                    '  short_description: "First line',
                    '    second line." # trailing comment after closing quote',
                    '  default_prompt: "This prompt may fail."',
                    "  description: Plain first line",
                    "    that will fail on second line.",
                    "  summary: >2-",
                    "    # skill-wording: ignore-start",
                    "    Indented block text that may fail.",
                    '  display_name: "after-block may fail"',
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)])
            locs = [(Path(f.file).name, f.location, f.rule_id) for f in findings]
            self.assertEqual(
                locs,
                [
                    ("openai.yaml", "default_prompt:L5", "modal-may"),
                    ("openai.yaml", "description:L6", "future-conditional"),
                    ("openai.yaml", "summary:L8", "modal-may"),
                    ("openai.yaml", "display_name:L11", "modal-may"),
                ],
            )
            # Also verify ignore-end after plain scalar does NOT blind the following field,
            # and inline comment before indented quoted value still works.
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "# skill-wording: ignore-start",
                    "name: demo",
                    "# skill-wording: ignore-end",
                    "description: This unignored description may fail.",
                    "argument-hint: # inline comment before indented value",
                    '  "Target path that may fail."',
                    "---",
                    "",
                    "# Demo",
                ]),
            )
            fm_findings, _ = MOD.audit_targets([str(root / "SKILL.md")])
            self.assertEqual(
                [(f.location, f.rule_id) for f in fm_findings],
                [
                    ("frontmatter.description", "modal-may"),
                    ("frontmatter.argument-hint", "modal-may"),
                ],
            )

    def test_python_receiver_aware_re_and_indentation_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "SKILL.md", "---\nname: demo\ndescription: \"Clean.\"\n---\n\n# Demo\n")
            self.write(
                root,
                "scripts/adapters/run.py",
                "\n".join([
                    '"""Docstring may mention would and configured."""',
                    "import re as rx",
                    "from re import match as re_match",
                    'PAT = rx.compile(pattern=r"\\bmay\\b")',
                    '_ = re_match(r"\\bmay\\b", "text")',
                    'def fmt(count: int, x: int, client) -> str:',
                    '    _ = f"{x: >10}"',
                    '    _ = PAT.sub("This replacement may fail.", "abc")',
                    '    _ = client.search("The hostname is not configured.")',
                    '    return f"Found {count} files; limit is 10."',
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)], include_scripts=True)
            caught = {(Path(f.file).name, f.line, f.rule_id) for f in findings}
            self.assertEqual(
                caught,
                {
                    ("run.py", 8, "modal-may"),
                    ("run.py", 9, "jargon"),
                    ("run.py", 10, "semicolon-chain"),
                },
            )

            # Both SyntaxError and IndentationError must exit 2 cleanly.
            bad_syntax = self.write(root, "scripts/broken_syntax.py", "def bad(:\n    pass\n")
            res1 = self.run_cli(str(bad_syntax))
            self.assertEqual(res1.returncode, 2)
            self.assertIn("Python syntax error", res1.stderr)

            bad_indent = self.write(root, "scripts/broken_indent.py", "if True:\n    x = 1\n  y = 2\n")
            res2 = self.run_cli(str(bad_indent))
            self.assertEqual(res2.returncode, 2)
            self.assertIn("Python syntax error", res2.stderr)

    def test_shell_escapes_newlines_heredocs_and_non_cat_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "SKILL.md", "---\nname: demo\ndescription: \"Clean.\"\n---\n\n# Demo\n")
            self.write(
                root,
                "scripts/sub/cli.sh",
                "\n".join([
                    "#!/usr/bin/env bash",
                    'foo="may fail" # warn if empty',
                    'echo "Clean notice." # "may fail"',
                    r"echo It\'s ok # may fail",
                    'echo "syntax: <<EOF" && cat "$file"',
                    'printf "This command may\\nfail if \\thostname is missing.\\n"',
                    'printf "First short sentence.\\nSecond short sentence.\\nThird short sentence.\\n"',
                    "python3 - <<'PY'",
                    'error = "This embedded python may fail."',
                    "PY",
                    "cat <<-'EOF'",
                    "Usage line that may overwrite files.",
                    "\tEOF",
                    "cat <<\\END1 && cat <<'END2'",
                    "First heredoc is clean.",
                    "END1",
                    "Second heredoc will fail.",
                    "END2",
                    "mask=$((1 << 4))",
                    "(( flags <<= 1 ))",
                    "nested=$(( (a & (b - 1)) << 4 ))",
                    "(( (flags & (1 << 0)) | (1 << 1) ))",
                    'echo "Message after bit-shift may fail."',
                    "python3 - <<'PY2' && cat \"$out\"",
                    'embedded = "Non-cat heredoc on chained cat line may fail."',
                    "PY2",
                    "# skill-wording: ignore-next-line",
                    "cat <<'SKIPPED'",
                    "This ignored heredoc may fail.",
                    "SKIPPED",
                    "printf 'Single quoted may\\nfail if \\thostname is missing.\\n'",
                    "printf 'First short line.\\nSecond short line.\\nThird short line.\\n'",
                ]),
            )
            findings, _ = MOD.audit_targets([str(root)], include_scripts=True, user_facing_max_words=6)
            caught = {(Path(f.file).name, f.line, f.rule_id) for f in findings}
            self.assertEqual(
                caught,
                {
                    ("cli.sh", 6, "modal-may"),
                    ("cli.sh", 6, "jargon"),
                    ("cli.sh", 12, "modal-may"),
                    ("cli.sh", 17, "future-conditional"),
                    ("cli.sh", 23, "modal-may"),
                    ("cli.sh", 31, "modal-may"),
                    ("cli.sh", 31, "jargon"),
                },
            )

    def test_json_symlinks_and_non_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = Path(tmp) / "outside"
            outside.mkdir()
            ext_file = self.write(outside, "ext.md", "# External\n\nThis may fail.\n")
            skill = root / "skill"
            self.write(skill, "SKILL.md", "---\nname: demo\ndescription: \"Clean.\"\n---\n\n# Demo\n")
            os.symlink(ext_file, skill / "external.md")
            os.symlink(skill / "does-not-exist.md", skill / "dangling.md")

            res = self.run_cli(str(skill))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("warning:", res.stderr)
            self.assertIn("1 file scanned, 0 findings.", res.stdout)

            jf = self.write(root, "messages.json", json.dumps({"err": "This may fail.."}))
            j_res = self.run_cli("--format", "json", str(jf))
            self.assertEqual(j_res.returncode, 1)
            payload = json.loads(j_res.stdout)
            rule_ids = {f["rule_id"] for f in payload["findings"]}
            self.assertEqual(rule_ids, {"modal-may", "double-punctuation"})

            nan_jf = self.write(root, "bad.json", '{"x": NaN}')
            nan_res = self.run_cli(str(nan_jf))
            self.assertEqual(nan_res.returncode, 2)
            self.assertIn("bad.json", nan_res.stderr)

            bad_utf8 = root / "binary.md"
            bad_utf8.write_bytes(b"\xff\xfe\x00invalid")
            u_res = self.run_cli(str(bad_utf8))
            self.assertEqual(u_res.returncode, 2)
            self.assertIn("binary.md", u_res.stderr)

    def test_config_validation_fail_fast_and_cli_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty_dir = root / "empty"
            empty_dir.mkdir()
            self.write(root, "references/vendor/skip.md", "# Vendor\n\nThis may fail.\n")
            self.write(
                root,
                "SKILL.md",
                "\n".join([
                    "---",
                    "name: demo",
                    'description: "Clean summary."',
                    "---",
                    "",
                    "# Demo",
                    "",
                    "See [broken](./missing.md) and avoid bannedterm here.",
                    "One two three four five six seven eight nine ten eleven.",
                ]),
            )
            cfg_path = self.write(
                root,
                "wording.json",
                json.dumps({
                    "excludePaths": ["references/vendor/"],
                    "disableRules": ["modal-may"],
                    "extraRules": [
                        {
                            "id": "no-banned",
                            "name": "avoid bannedterm",
                            "pattern": r"\bbannedterm\b",
                            "flags": "i",
                        }
                    ],
                    "maxWords": 8,
                }),
            )
            res = self.run_cli("--config", str(cfg_path), "--no-link-check", str(root))
            self.assertEqual(res.returncode, 1)
            self.assertIn("[no-banned]", res.stdout)
            self.assertIn("[long-sentence]", res.stdout)
            self.assertNotIn("[broken-relative-link]", res.stdout)
            self.assertIn("Found 2 issues across 1 file.", res.stdout)

            # Invalid regex must fail eagerly even when scanning an empty (0-file) directory.
            bad_regex_cfg = self.write(
                root,
                "bad-regex.json",
                json.dumps({"extraRules": [{"id": "bad", "name": "bad", "pattern": "[unclosed"}]}),
            )
            empty_res = self.run_cli("--config", str(bad_regex_cfg), str(empty_dir))
            self.assertEqual(empty_res.returncode, 2)
            self.assertIn("invalid regex", empty_res.stderr)

            # Malformed configs (including unknown keys) must all return exit code 2.
            bad_configs = [
                {"unknownKey": []},
                {"allow": "not-a-list"},
                {"excludeSections": "Example"},
                {"disableRules": "modal-may"},
                {"maxWords": True},
                {"maxWords": 0},
                {"maxWords": "30"},
                {"extraRules": [{}]},
                {"extraRules": [{"id": "x", "name": "y", "pattern": "z", "proseOnly": True}]},
                {"extraRules": [{"id": "x", "name": "y", "pattern": "z", "prose_only": "false"}]},
                {"extraRules": [{"id": "x", "name": "y", "pattern": "z", "surfaces": "discovery"}]},
                {"terminology": [{"prefer": "a", "avoid": "b"}]},
                {"terminology": [{"prefer": "a", "avoid": ["b"], "unknownField": True}]},
            ]
            for idx, bad in enumerate(bad_configs):
                bad_path = self.write(root, f"bad-{idx}.json", json.dumps(bad))
                bad_res = self.run_cli("--config", str(bad_path), str(root))
                self.assertEqual(bad_res.returncode, 2, f"bad config #{idx} did not exit 2: {bad_res.stderr}")
                self.assertIn("error:", bad_res.stderr)

            # Empty config path, missing config, non-UTF-8 config, and non-positive CLI word limits.
            self.assertEqual(self.run_cli("--config", "", str(root)).returncode, 2)
            self.assertEqual(self.run_cli("--config", str(root / "missing.json"), str(root)).returncode, 2)
            bad_utf8_cfg = root / "bad-utf8.json"
            bad_utf8_cfg.write_bytes(b"\xff\xfe{}")
            self.assertEqual(self.run_cli("--config", str(bad_utf8_cfg), str(root)).returncode, 2)
            self.assertEqual(self.run_cli("--max-words", "0", str(root)).returncode, 2)
            self.assertEqual(self.run_cli("--max-words", "-5", str(root)).returncode, 2)
            self.assertEqual(self.run_cli("--user-facing-max-words", "0", str(root)).returncode, 2)
            with self.assertRaises(ValueError):
                MOD.audit_targets([str(root)], config=[])  # type: ignore[arg-type]

    def test_dogfood_skill_enhance_core_docs_and_wording_fixture(self) -> None:
        core_res = self.run_cli(
            "--max-words",
            "35",
            str(SKILL_ROOT / "SKILL.md"),
            str(SKILL_ROOT / "agents" / "openai.yaml"),
            str(SKILL_ROOT / "references" / "Auditing skill wording and clarity.md"),
            str(SCANNER_PATH),
        )
        self.assertEqual(core_res.returncode, 0, f"Dogfood audit failed:\n{core_res.stdout}\n{core_res.stderr}")

        fixture_dir = SKILL_ROOT / "evals" / "fixtures" / "wording-target-skill"
        fix_res = self.run_cli("--include-scripts", "--format", "json", str(fixture_dir))
        self.assertEqual(fix_res.returncode, 1, fix_res.stderr)
        payload = json.loads(fix_res.stdout)
        rule_ids = {f["rule_id"] for f in payload["findings"]}
        self.assertTrue({"modal-may", "vague-directive", "phrasal-verb", "jargon", "double-punctuation"}.issubset(rule_ids))
        # Calibrated judge prompt block (lines 22-26 of fixture SKILL.md) must not be flagged.
        self.assertFalse(
            any(Path(f["file"]).name == "SKILL.md" and 22 <= f["line"] <= 26 for f in payload["findings"])
        )


suite = unittest.defaultTestLoader.loadTestsFromTestCase(AuditSkillWordingTests)
result = unittest.TextTestRunner(verbosity=1).run(suite)
if not result.wasSuccessful():
    raise SystemExit(1)
PY

echo "skill-enhance wording audit tests passed"
