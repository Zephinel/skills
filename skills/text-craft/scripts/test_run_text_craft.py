#!/usr/bin/env python3
"""Self-tests for run_text_craft.py (Python stdlib unittest only)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_text_craft  # noqa: E402


class RunTextCraftTests(unittest.TestCase):
    def write(self, root: Path, rel: str, content: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_unified_scan_routes_files_and_ranks_p0_before_p1_and_p2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            css = self.write(
                root,
                "styles.css",
                "\n".join([
                    ".badge {",
                    "  overflow: hidden;",
                    "  line-height: 1;",
                    "}",
                ]),
            )
            tsx = self.write(
                root,
                "Panel.tsx",
                "\n".join([
                    'import React from "react";',
                    'const notice = "The hostname may fail; retry now.";',
                    "export function Panel() {",
                    "  return (",
                    "    <section>",
                    '      <span className="uppercase">Release Notes</span>',
                    "      <p>{notice}</p>",
                    "    </section>",
                    "  );",
                    "}",
                ]),
            )
            md = self.write(
                root,
                "guide.md",
                "\n".join([
                    "# Guide",
                    "",
                    "Read [missing](missing-doc.md) before starting.",
                ]),
            )

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run_text_craft.main(["--format", "json", str(css), str(tsx), str(md)])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["errors"], [])

            findings = payload["findings"]
            severities = [f["severity"] for f in findings]
            # Strictly non-decreasing P0 -> P1 -> P2 order
            rank = {"P0": 0, "P1": 1, "P2": 2}
            self.assertEqual([rank[s] for s in severities], sorted(rank[s] for s in severities))

            pairs = {(f["severity"], f["phase"], f["rule_id"]) for f in findings}
            self.assertIn(("P0", "typography", "clipped-descender-risk"), pairs)
            self.assertIn(("P0", "wording", "broken-relative-link"), pairs)
            self.assertIn(("P1", "wording", "modal-may"), pairs)
            self.assertIn(("P1", "wording", "jargon"), pairs)
            self.assertIn(("P2", "typography", "all-caps-no-tracking"), pairs)

    def test_css_only_target_skips_wording_scanner_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            css = self.write(
                root,
                "clean.css",
                "\n".join([
                    "/* may look like prose inside a comment, must not run wording scanner */",
                    "body {",
                    '  font-family: "Inter", "PingFang SC", sans-serif;',
                    "  line-height: 1.6;",
                    "}",
                ]),
            )
            findings, statuses, errors = run_text_craft.run_text_craft([str(css)])
            self.assertEqual(errors, [])
            self.assertEqual(findings, [])
            status_map = {s.phase: s.status for s in statuses}
            self.assertEqual(status_map["wording"], "skipped")
            self.assertEqual(status_map["typography"], "ok")

    def test_missing_companion_fails_loudly_unless_allow_partial_with_one_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty_skills = root / "empty-skills"
            empty_skills.mkdir()
            tsx = self.write(
                root,
                "Card.tsx",
                'export const Card = () => <div className="uppercase">Status</div>;\n',
            )

            # Both missing -> must error even with allow_partial=True (never silent 0 findings)
            _f, _s, errors_both = run_text_craft.run_text_craft(
                [str(tsx)],
                allow_partial=True,
                search_roots=[empty_skills],
            )
            self.assertTrue(errors_both)

            # One companion available via explicit override, other missing -> errors by default
            repo_typo = Path(__file__).resolve().parent.parent.parent / "typography" / "scripts" / "scan_typography.py"
            _f2, _s2, errors_strict = run_text_craft.run_text_craft(
                [str(tsx)],
                typography_scanner=str(repo_typo),
                allow_partial=False,
                search_roots=[empty_skills],
            )
            self.assertTrue(errors_strict)

            # With allow_partial=True -> runs typography and reports wording=missing transparently
            findings_partial, statuses_partial, errors_partial = run_text_craft.run_text_craft(
                [str(tsx)],
                typography_scanner=str(repo_typo),
                allow_partial=True,
                search_roots=[empty_skills],
            )
            self.assertEqual(errors_partial, [])
            status_map = {s.phase: s.status for s in statuses_partial}
            self.assertEqual(status_map["wording"], "missing")
            self.assertEqual(status_map["typography"], "ok")
            self.assertEqual([(f.phase, f.rule_id) for f in findings_partial], [("typography", "all-caps-no-tracking")])

    def test_clean_mixed_directory_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(
                root,
                "styles.css",
                'body { font-family: "Inter", "PingFang SC", sans-serif; line-height: 1.65; }\n',
            )
            self.write(
                root,
                "copy.md",
                "# Overview\n\nThis guide explains how to set line height and spacing.\n",
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run_text_craft.main([str(root)])
            self.assertEqual(rc, 0)
            self.assertIn("OK: 0 text-craft findings.", buf.getvalue())

    def test_cross_scanner_path_normalization_and_overlapping_target_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src_dir = root / "src"
            tsx = self.write(
                root,
                "src/Panel.tsx",
                "\n".join([
                    'const msg = "This may fail.";',
                    'export const Panel = () => <span className="uppercase">{msg}</span>;',
                ]),
            )
            orig_cwd = Path.cwd()
            try:
                os.chdir(root)
                # Pass overlapping directory + absolute path to the same file
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = run_text_craft.main(["--format", "json", str(src_dir), str(tsx.resolve()), "src/Panel.tsx"])
            finally:
                os.chdir(orig_cwd)

            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["errors"], [])
            findings = payload["findings"]
            # Both wording and typography normalize to identical cwd-relative POSIX path, with zero duplicates
            self.assertEqual({f["file"] for f in findings}, {"src/Panel.tsx"})
            pairs = [(f["phase"], f["rule_id"]) for f in findings]
            self.assertEqual(
                pairs,
                [
                    ("wording", "modal-may"),
                    ("typography", "all-caps-no-tracking"),
                ],
            )

    def test_dash_prefixed_target_filename_is_passed_after_option_terminator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.write(root, "-bad.md", "This may fail。\n同时导出SVG 文件 ， 以及 PDF。\n")
            orig_cwd = Path.cwd()
            try:
                os.chdir(root)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = run_text_craft.main(["--format", "json", "--", "-bad.md"])
            finally:
                os.chdir(orig_cwd)

            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["errors"], [])
            rules = {(f["phase"], f["rule_id"]) for f in payload["findings"]}
            self.assertIn(("wording", "modal-may"), rules)
            self.assertIn(("typography", "cjk-punct-extra-space"), rules)

    def test_companion_discovery_supports_codex_home_and_symlinked_hub(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            # 1. $CODEX_HOME/skills fallback
            codex_home = root / "custom-codex"
            codex_scanner = self.write(codex_home, "skills/plain-wording/scripts/scan_wording.py", "# stub\n")
            fake_home = root / "empty-home"
            fake_home.mkdir()
            with (
                mock.patch.dict(os.environ, {"CODEX_HOME": str(codex_home)}, clear=False),
                mock.patch.object(Path, "home", return_value=fake_home),
                mock.patch.object(run_text_craft, "__file__", str(root / "isolated" / "text-craft" / "scripts" / "run_text_craft.py")),
            ):
                found = run_text_craft.discover_companion_scanner("plain-wording", "scan_wording.py")
            self.assertEqual(found, codex_scanner.resolve())

            # 2. Symlinked multi-source hub: lexical parent finds sibling even when resolved parents differ
            src_a = root / "repo-a" / "text-craft" / "scripts"
            src_a.mkdir(parents=True)
            real_runner = src_a / "run_text_craft.py"
            real_runner.write_text(Path(run_text_craft.__file__).read_text(encoding="utf-8"), encoding="utf-8")

            src_b = root / "repo-b" / "plain-wording" / "scripts"
            src_b.mkdir(parents=True)
            real_wording = src_b / "scan_wording.py"
            real_wording.write_text(
                "import json, sys\nprint(json.dumps([]))\n",
                encoding="utf-8",
            )

            hub = root / "hub-skills"
            hub.mkdir()
            (hub / "text-craft").symlink_to(root / "repo-a" / "text-craft")
            (hub / "plain-wording").symlink_to(root / "repo-b" / "plain-wording")

            doc = self.write(root, "sample.txt", "Clean plain sentence.\n")
            env = {k: v for k, v in os.environ.items() if k != "CODEX_HOME"}
            env["HOME"] = str(fake_home)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(hub / "text-craft" / "scripts" / "run_text_craft.py"),
                    "--only",
                    "wording",
                    "--format",
                    "json",
                    str(doc),
                ],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["scanners"][0]["status"], "ok")
            self.assertEqual(payload["scanners"][0]["scanner"], str(real_wording.resolve()))

    def test_json_mode_emits_structured_error_payload_on_missing_path(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = run_text_craft.main(["--format", "json", "/nonexistent/path/definitely-missing.md"])
        self.assertEqual(rc, 2)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["count"], 0)
        self.assertEqual(payload["findings"], [])
        self.assertTrue(payload["errors"])
        self.assertIn("path not found", payload["errors"][0])


if __name__ == "__main__":
    unittest.main()
