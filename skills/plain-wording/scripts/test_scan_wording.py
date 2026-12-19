#!/usr/bin/env python3
"""Comprehensive self-tests for scan_wording.py (Python stdlib unittest only)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_wording  # noqa: E402


class ScanWordingTests(unittest.TestCase):
    def write(self, root: Path, rel: str, content: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_ts_jsx_regex_increment_and_imports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tsx_file = self.write(
                root,
                "view.tsx",
                "\n".join([
                    'import { x } from "@acme/provider"; // trailing comment',
                    "const ratio = i++ / n; // don't divide by zero",
                    "const dec = j-- / m; // don't underflow",
                    "const re = /'/g;",
                    "const blockRe = /\\/\\*/;",
                    'export const a = <div><span>OK</span><Input placeholder="This may fail." /></div>;',
                    "export const b = <span>Done</span>; // don't change",
                    'export const c = `The search may read ${count === 1 ? "1 file" : `${count} files`}.`;',
                    'export const semi = "First statement; second statement.";',
                ]),
            )
            findings = scan_wording.scan_files([str(tsx_file)])
            pairs = [(f.line, f.surface, f.rule_id) for f in findings]
            self.assertEqual(
                pairs,
                [
                    (6, "ui", "modal-may"),
                    (8, "ui", "modal-may"),
                    (9, "ui", "semicolon-chain"),
                ],
            )

    def test_rust_kotlin_nested_comments_raw_strings_and_go_imports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rs_file = self.write(
                root,
                "lib.rs",
                "\n".join([
                    "const CH: char = 'x';",
                    "/* outer",
                    "/* inner */",
                    'let commented_out = "This may stay commented.";',
                    "*/",
                    "pub fn greet<'a>(name: &'a str) -> &'static str {",
                    '    let raw = r#"Raw string with \' and no issue."#;',
                    '    "This may fail." // will stay ignored in comment',
                    "}",
                ]),
            )
            kt_file = self.write(
                root,
                "msg.kt",
                "\n".join([
                    'val dir = """C:\\temp\\"""',
                    'val quoted = """hello""""',
                    'val msg = "This may fail."',
                ]),
            )
            go_file = self.write(
                root,
                "msg.go",
                "\n".join([
                    "package msg",
                    "import (",
                    '    "fmt" // formatting (stdlib)',
                    '    "github.com/acme/provider"',
                    ")",
                    'const raw = `don\'t worry about path C:\\tmp\\`',
                    'const warn = `This may fail.`',
                    'const next = "Go back to settings."',
                ]),
            )
            findings = scan_wording.scan_files([str(rs_file), str(kt_file), str(go_file)])
            triples = [(Path(f.file).name, f.line, f.rule_id) for f in findings]
            self.assertEqual(
                triples,
                [
                    ("lib.rs", 8, "modal-may"),
                    ("msg.kt", 3, "modal-may"),
                    ("msg.go", 7, "modal-may"),
                    ("msg.go", 8, "phrasal-verb"),
                ],
            )

    def test_python_fstrings_raw_fstrings_escapes_bytes_and_decorators(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pf = self.write(
                root,
                "messages.py",
                "\n".join([
                    '"""Module docstring mentioning configured hostname."""',
                    'RAW_BYTES = b"This may stay raw bytes."',
                    'RAW_FSTR = rf"Prefix \\nwill stay raw {count}"',
                    'FSTR = f"This may fail for {count} files."',
                    'ESCAPED = "First line.\\nmay fail."',
                    'HASH_STR = "# plain-wording: ignore-start"',
                    'AFTER = "Go back to start."',
                    "",
                    "# plain-wording: ignore-next-line",
                    "@staticmethod",
                    "def ignored_fn():",
                    '    """This may be ignored above decorator."""',
                    "    return None",
                    "",
                    "if True:",
                    "    def public_in_if():",
                    '        """This function simply parses a file and handles errors appropriately.',
                    "",
                    "        ```python",
                    "        # plain-wording: ignore-start",
                    "        ```",
                    "        This line after fence will still be checked.",
                    "",
                    "        >>> x = 1; y = 2",
                    "        ...",
                    '        """',
                    "        return None",
                    "",
                    "def outer():",
                    "    def _private_nested():",
                    '        """Private helper that may say anything."""',
                    "        return None",
                ]),
            )
            ui_findings = scan_wording.scan_files([str(pf)], surface="ui")
            self.assertEqual(
                [(f.line, f.rule_id) for f in ui_findings],
                [(4, "modal-may"), (5, "modal-may"), (7, "phrasal-verb")],
            )

            doc_findings = scan_wording.scan_files([str(pf)], surface="doc-comments")
            self.assertEqual(
                [(f.line, f.rule_id) for f in doc_findings],
                [
                    (17, "vague-directive"),
                    (17, "minimizing-filler"),
                    (22, "future-conditional"),
                ],
            )

    def test_jsdoc_tags_nested_templates_and_javadoc_inline_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ts_file = self.write(
                root,
                "api.ts",
                "\n".join([
                    'const tmpl = `${fn("`")}`;',
                    "/*** Section banner that may be skipped */",
                    "/**",
                    " * Connects to the configured hostname.",
                    " * Supports {@code a; b} inline code.",
                    " * @param host - Target hostname.",
                    " * @returns Will return null.",
                    " * @deprecated May be removed in v4.",
                    " */",
                    "export function connect(host: string) {",
                    "  const re = /'/g;",
                    '  return "Connected";',
                    "}",
                    "/**",
                    " * Will fail after regex.",
                    " */",
                    "export function afterRegex() {}",
                ]),
            )
            findings = scan_wording.scan_files([str(ts_file)], surface="doc-comments")
            self.assertEqual(
                [(f.line, f.rule_id) for f in findings],
                [
                    (7, "future-conditional"),
                    (8, "modal-may"),
                    (15, "future-conditional"),
                ],
            )

    def test_godoc_groups_nested_generics_directives_and_ignores(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            go_file = self.write(
                root,
                "client.go",
                "\n".join([
                    "// Package client provides HTTP helpers.",
                    "package client",
                    "",
                    "// plain-wording: ignore-start",
                    "// Connect may fail on timeout.",
                    "// plain-wording: ignore-end",
                    "func (c *Client) Connect() {}",
                    "",
                    "// EmbedFS will serve static files.",
                    "//go:embed static/*",
                    "var EmbedFS string",
                    "",
                    "const (",
                    "    // DefaultTimeout will wait 30s.",
                    "    DefaultTimeout = 30",
                    "    // internalTimeout may stay unexported.",
                    "    internalTimeout = 10",
                    ")",
                    "",
                    "type Config struct {",
                    "    TLS struct {",
                    "        Cert string",
                    "    }",
                    "    // BaseURL may be empty.",
                    "    BaseURL string",
                    "}",
                    "",
                    "type Box[T any] struct {",
                    "    // Value will default to zero.",
                    "    Value T",
                    "}",
                    "",
                    "// Example shows a fenced code block with a directive:",
                    "// ```go",
                    "// // plain-wording: ignore-start",
                    "// ```",
                    "// AfterFence will still be checked.",
                    "func Example() {}",
                ]),
            )
            findings = scan_wording.scan_files([str(go_file)], surface="doc-comments")
            self.assertEqual(
                [(f.line, f.rule_id) for f in findings],
                [
                    (9, "future-conditional"),
                    (14, "future-conditional"),
                    (24, "modal-may"),
                    (29, "future-conditional"),
                    (37, "future-conditional"),
                ],
            )

    def test_markdown_commonmark_inline_code_fences_tables_entities_and_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, "docs/existing.md", "# Existing\n\nAll good.\n")
            self.write(root, "docs/my guide.md", "# Guide\n\nAll good.\n")
            self.write(root, "docs/api(1).md", "# API\n\nAll good.\n")
            doc = self.write(
                root,
                "docs/guide.md",
                "\n".join([
                    "---",
                    "title: This may appear in frontmatter",
                    "---",
                    "# Integration Guide",
                    "",
                    "```foo``` may fail at line start.",
                    "Use `` `may` `` inside multi-backtick spans.",
                    "Read &amp; write permissions using &lt;dir&gt;.",
                    "Released on May 15, 2026. Plugins can be written in TypeScript.",
                    "<!-- multi",
                    "comment --> Documenting `plain-wording: ignore-start`. This may fail.",
                    "<!-- avoid `foo --> See `bar`.",
                    "This line still runs and will be caught.",
                    'Links: [OK](existing.md "Item 1) may differ"), [ParenTitle](existing.md (Item 1)), [Spaced](<my guide.md> "Notes (v2) may differ"), [Parens](api(1).md), [Root](/docs/x), [CDN](//cdn.example.com/a.js), <https://example.com/may/will>, [![Badge](missing-badge.png)](existing.md), [Missing](missing.md).',
                    "Non-links: [TODO](fix this later), [x](foo(bar baz)), and [NOTE](this may fail).",
                    "",
                    "[ref]: https://example.com/may/will",
                    "",
                    "| Option | Values | Notes |",
                    "| --- | --- | --- |",
                    "| `mode` | `'may' | 'will'` | Escaped \\| pipe stays clean. |",
                    "| `bad` | `1` | This may fail. |",
                    "",
                    "## `v1` Migration",
                    "",
                    "<!-- plain-wording: surface=ui -->",
                    "Excluded section may say anything and must not leak surface.",
                    "",
                    "## Next Section",
                    "",
                    "The configured hostname applies here.",
                ]),
            )
            config = {"excludeSections": ["v1 Migration"]}
            findings = scan_wording.scan_files([str(doc)], config=config)
            triples = [(f.line, f.surface, f.rule_id) for f in findings]
            self.assertEqual(
                triples,
                [
                    (6, "docs", "modal-may"),
                    (11, "docs", "modal-may"),
                    (13, "docs", "future-conditional"),
                    (14, "docs", "broken-relative-link"),
                    (14, "docs", "broken-relative-link"),
                    (15, "docs", "modal-may"),
                    (22, "docs", "modal-may"),
                ],
            )

    def test_rst_and_mdx_block_skipping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rst = self.write(
                root,
                "guide.rst",
                "\n".join([
                    "Guide",
                    "=====",
                    "",
                    ".. code-block:: python",
                    "",
                    "   # This may fail inside RST code block",
                    "   x = 1; y = 2",
                    "",
                    "This prose may fail.",
                ]),
            )
            mdx = self.write(
                root,
                "page.mdx",
                "\n".join([
                    "import {",
                    "  MayComponent,",
                    "} from './may-will';",
                    "export const meta = {",
                    '  title: "Guide",',
                    "}",
                    "# Integration Guide",
                    "This MDX prose will fail.",
                ]),
            )
            findings = scan_wording.scan_files([str(rst), str(mdx)])
            self.assertEqual(
                [(Path(f.file).name, f.line, f.rule_id) for f in findings],
                [("guide.rst", 9, "modal-may"), ("page.mdx", 8, "future-conditional")],
            )

    def test_allowlist_no_word_fusion_and_disable_structural_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = self.write(
                root,
                "doc.md",
                "\n".join([
                    "Use the You Shall Pass the mode.",
                    "You Shall Pass You Shall Pass.",
                    "This will allow access.",
                    "See [Broken](missing.md) and [Allowed](placeholder.md).",
                    "One two three four five six seven eight nine ten eleven twelve.",
                ]),
            )
            findings = scan_wording.scan_files(
                [str(doc)],
                config={
                    "allow": ["allow", "will allow", "You Shall Pass", "placeholder.md"],
                    "disableRules": ["broken-relative-link", "long-sentence"],
                    "docsMaxWords": 5,
                },
            )
            self.assertEqual(findings, [])

    def test_ui_jargon_and_non_native_vs_docs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ui_file = self.write(
                root,
                "ui.ts",
                "\n".join([
                    'export const a = "Select a provider for your hostname.";',
                    'export const b = "The file can be written now.";',
                    'export const c = "Please note that this simply opens settings.";',
                    'export const d = "Do not write over or take out this key.";',
                ]),
            )
            findings = scan_wording.scan_files([str(ui_file)], surface="ui")
            self.assertEqual(
                [(f.line, f.rule_id) for f in findings],
                [
                    (1, "jargon"),
                    (2, "non-native"),
                    (3, "minimizing-filler"),
                    (4, "phrasal-verb"),
                ],
            )

    def test_ignore_directives_both_prefixes_and_exclude_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.write(
                root,
                "model-copy.ts",
                "\n".join([
                    "// plain-ui-copy: ignore-next-line",
                    'export const legacy = "This may happen.";',
                    "/* plain-wording: ignore-start */",
                    'export const block = "It will also be skipped.";',
                    "/* plain-wording: ignore-end */",
                    "export const calibrated = {",
                    '  q1: "Does it do something that would fail?",',
                    "};",
                    'export const caught = "This will still be caught.";',
                ]),
            )
            config = {
                "excludeBlocks": [{"file": None, "start": "export const calibrated =", "end": "};"}],
            }
            findings = scan_wording.scan_files([str(target)], config=config)
            self.assertEqual([(f.line, f.rule_id) for f in findings], [(9, "future-conditional")])

    def test_paths_chinese_and_config_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, ".github/note.md", "This may be excluded.\n")
            self.write(root, "github/note.md", "This may stay included.\n")
            self.write(root, "docs/vendor/a.md", "This may be excluded without trailing slash.\n")
            zh = self.write(
                root,
                "zh.md",
                "只需简单运行脚本并适当处理错误。\n此接口在项目目录中读取配置。\n打开workspace目录查看。\n",
            )

            findings = scan_wording.scan_files(
                [str(root / ".github/note.md"), str(root / "github/note.md"), str(root / "docs/vendor/a.md"), str(zh)],
                config={
                    "excludePaths": [".github/", r"docs\vendor"],
                    "terminology": [{"prefer": "工作区", "avoid": ["项目目录", "workspace"], "surfaces": ["docs"]}],
                },
            )
            self.assertEqual(
                [(Path(f.file).name, f.line, f.rule_id) for f in findings],
                [
                    ("note.md", 1, "modal-may"),
                    ("zh.md", 1, "vague-directive"),
                    ("zh.md", 1, "minimizing-filler"),
                    ("zh.md", 2, "terminology"),
                    ("zh.md", 3, "terminology"),
                ],
            )

            invalid_configs = [
                {"unknownKey": True},
                {"allow": "not-a-list"},
                {"disableRules": "modal-may"},
                {"uiMaxWords": True},
                {"docsMaxWords": "30"},
                {"extraRules": [{"id": "x", "pattern": "y"}]},
                {"extraRules": [{"id": "x", "name": "n", "pattern": "[unclosed"}]},
                {"extraRules": [{"id": "x", "name": "n", "pattern": "y", "surfaces": ["bad"]}]},
                {"terminology": [{"prefer": "", "avoid": ["x"]}]},
            ]
            for bad in invalid_configs:
                with self.assertRaises(ValueError, msg=f"Expected ValueError for {bad!r}"):
                    scan_wording.validate_config(bad)

    def test_cli_main_exit_codes_and_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = self.write(root, "clean.md", "# Clean\n\nEverything works.\n")
            dirty = self.write(root, "dirty.md", "# Dirty\n\nThis may fail. See [Missing](missing.md).\n")

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code_ok = scan_wording.main([str(clean)])
            self.assertEqual(code_ok, 0)
            self.assertIn("OK: 0 findings.", out.getvalue())

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code_dirty = scan_wording.main(["--format", "json", "--no-link-check", str(dirty)])
            self.assertEqual(code_dirty, 1)
            parsed = json.loads(out.getvalue())
            self.assertEqual([(item["line"], item["rule_id"]) for item in parsed], [(3, "modal-may")])

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code_err = scan_wording.main([str(root / "does-not-exist.md")])
            self.assertEqual(code_err, 2)
            self.assertIn("error:", err.getvalue())

            err2 = io.StringIO()
            with contextlib.redirect_stderr(err2):
                code_bad_limit = scan_wording.main(["--max-words", "0", str(clean)])
            self.assertEqual(code_bad_limit, 2)
            self.assertIn("positive integer", err2.getvalue())


if __name__ == "__main__":
    unittest.main()
