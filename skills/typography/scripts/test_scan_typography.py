#!/usr/bin/env python3
"""Comprehensive self-tests for scan_typography.py (Python stdlib unittest only)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_typography  # noqa: E402


class ScanTypographyTests(unittest.TestCase):
    def write(self, root: Path, rel: str, content: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_css_descender_clipping_fixed_leading_display_and_inline_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            css = self.write(
                root,
                "styles.css",
                "\n".join([
                    ".badge {",
                    "  overflow: hidden;",
                    "  line-height: 1.05;",
                    "}",
                    ".tight-body {",
                    "  font-size: 20px;",
                    "  line-height: 21px;",
                    "}",
                    "h1 {",
                    "  font-size: 48px;",
                    "  line-height: 52px;",
                    "}",
                    ".colliding-hero {",
                    "  font-size: 48px;",
                    "  line-height: 44px;",
                    "}",
                    ".hero-title {",
                    "  font-size: 48px;",
                    "  line-height: 1.5;",
                    "}",
                    ".eyebrow {",
                    "  text-transform: uppercase;",
                    "}",
                    ".article p {",
                    "  text-align: justify;",
                    "}",
                    ":not(pre) > code {",
                    "  font-size: 1em;",
                    "}",
                ]),
            )
            findings = scan_typography.scan_files([str(css)])
            got = [(f.line, f.severity, f.rule_id) for f in findings]
            self.assertEqual(
                got,
                [
                    (3, "P0", "clipped-descender-risk"),
                    (7, "P1", "fixed-px-line-height"),
                    (15, "P1", "fixed-px-line-height"),
                    (19, "P2", "display-heading-loose-leading"),
                    (22, "P2", "all-caps-no-tracking"),
                    (25, "P1", "justify-without-hyphens"),
                    (28, "P2", "inline-code-unscaled"),
                ],
            )

    def test_scss_nested_blocks_escaped_quotes_kerning_heading_margins_and_inline_code_base(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scss = self.write(
                root,
                "nested.scss",
                "\n".join([
                    ".prose {",
                    "  font-size: 20px;",
                    "  code {",
                    "    font-size: 16px;",
                    "  }",
                    "}",
                    ".btn {",
                    "  overflow: hidden;",
                    "  line-height: 1;",
                    "  &:hover {",
                    "    color: red;",
                    "  }",
                    "}",
                    ".quote::before {",
                    '  content: "\\";";',
                    "  text-transform: uppercase;",
                    "  font-kerning: none;",
                    "}",
                    "h2 {",
                    "  margin: 16px 0;",
                    "}",
                    "h3 {",
                    "  margin: 24px 0 8px;",
                    "}",
                    "h4 {",
                    "  margin: 0;",
                    "}",
                ]),
            )
            findings = scan_typography.scan_files([str(scss)])
            got = [(f.line, f.rule_id) for f in findings]
            self.assertEqual(
                got,
                [
                    (9, "clipped-descender-risk"),
                    (16, "all-caps-no-tracking"),
                    (17, "disabled-font-kerning"),
                    (20, "symmetric-heading-margin"),
                ],
            )

            same_px_prose = self.write(
                root,
                "prose16.css",
                ".prose { font-size: 16px; }\n.prose code { font-size: 16px; }\n",
            )
            self.assertEqual(
                [(f.line, f.rule_id) for f in scan_typography.scan_files([str(same_px_prose)])],
                [(2, "inline-code-unscaled")],
            )

    def test_cjk_font_stack_var_cross_platform_and_per_family_webfont_calibration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stacks_css = self.write(
                root,
                "stacks.css",
                "\n".join([
                    ".ok-var { font-family: var(--font-inter), 'PingFang SC', sans-serif; }",
                    ".ok-cross { font-family: 'Inter', 'PingFang SC', 'Segoe UI', sans-serif; }",
                    ".lang-switch { font-family: 'PingFang SC', sans-serif; }",
                    "button[lang='zh'] { font-family: 'PingFang SC', sans-serif; }",
                    ".bad-cjk-var { font-family: var(--font-cjk), 'Inter', sans-serif; }",
                    "body:lang(zh) {",
                    "  font-family: 'PingFang SC', 'Inter', sans-serif;",
                    "  letter-spacing: -0.02em;",
                    "}",
                ]),
            )
            self.assertEqual(
                [(f.line, f.rule_id) for f in scan_typography.scan_files([str(stacks_css)])],
                [
                    (5, "cjk-first-font-stack"),
                    (7, "cjk-first-font-stack"),
                    (8, "negative-tracking-on-cjk"),
                ],
            )

            # A size-adjust on one family ("Paired Latin") must NOT silence an uncalibrated swapping "Newsreader"
            partial_fonts = self.write(
                root,
                "partial-fonts.css",
                "\n".join([
                    "@font-face {",
                    '  font-family: "Paired Latin";',
                    '  src: local("Inter");',
                    "  size-adjust: 104%;",
                    "}",
                    "@font-face {",
                    '  font-family: "Lucide Icons";',
                    '  src: url("/fonts/lucide.woff2") format("woff2");',
                    "  font-display: swap;",
                    "}",
                    "@font-face {",
                    '  font-family: "Newsreader";',
                    '  src: url("/fonts/newsreader.woff2") format("woff2");',
                    "  font-display: swap;",
                    "}",
                    "@font-face {",
                    '  font-family: "Editorial Display";',
                    '  src: url("/fonts/editorial.woff2") format("woff2");',
                    "  font-display: block;",
                    "}",
                ]),
            )
            self.assertEqual(
                [(f.line, f.rule_id) for f in scan_typography.scan_files([str(partial_fonts)])],
                [
                    (11, "uncalibrated-webfont"),
                    (16, "uncalibrated-webfont"),
                ],
            )

            stack_paired_fonts = self.write(
                root,
                "paired-fonts.css",
                "\n".join([
                    "@font-face {",
                    '  font-family: "Newsreader";',
                    '  src: url("/fonts/newsreader.woff2") format("woff2");',
                    "  font-display: swap;",
                    "}",
                    "@font-face {",
                    '  font-family: "Editorial Georgia";',
                    '  src: local("Georgia");',
                    "  size-adjust: 94.5%;",
                    "  ascent-override: 98%;",
                    "  descent-override: 26%;",
                    "}",
                    ".title {",
                    '  font-family: "Newsreader", "Editorial Georgia", serif;',
                    "}",
                ]),
            )
            self.assertEqual(scan_typography.scan_files([str(stack_paired_fonts)]), [])

    def test_tailwind_prefix_grouping_slash_leading_tracking_units_and_tsx_generics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tsx = self.write(
                root,
                "Hero.tsx",
                "\n".join([
                    'import React from "react";',
                    'const ok = (x: Array<string>) => "中文ABC ， 128 GB" && x.length < 10;',
                    'export const f = <T extends string>(x: T) => "中文ABC ， 128 GB";',
                    "const cmp = 1 <2 && 4 > 3;",
                    "export function Hero() {",
                    "  return (",
                    "    <section>",
                    '      <p className="text-base leading-relaxed md:text-5xl md:leading-tight">Responsive hero</p>',
                    '      <span className="uppercase tracking-[0.06rem]">Valid rem tracking</span>',
                    '      <span className="uppercase tracking-[0.5px]">Valid decimal px tracking</span>',
                    '      <span className="tracking-wide md:uppercase">Inherited base tracking</span>',
                    '      <span className="uppercase tracking-[0.08m]">Invalid m unit</span>',
                    '      <div className="truncate text-xs/none">paying</div>',
                    '      <h1 className="text-5xl/relaxed text-center indent-4">排版本身就是结构。</h1>',
                    '      <h2 className="text-3xl text-center">多行居中补偿<span className="-mr-[0.5em]">。</span></h2>',
                    '      <h2 className="text-3xl text-center" style={{ paddingInlineStart: "0.5em" }}>单行内联补偿。</h2>',
                    '      <h2 className="text-3xl text-center">多行内联补偿<span style={{ marginInlineEnd: "-0.5em" }}>。</span></h2>',
                    '      <h3 className="text-lg my-4">Equal vertical heading margin</h3>',
                    '      <p className="text-justify">Keep a copy on your<br />device with 128 GB storage.</p>',
                    "      <p>Safe unit 128&nbsp;GB and <code>128 GB</code> inside code.</p>",
                    "    </section>",
                    "  );",
                    "}",
                ]),
            )
            findings = scan_typography.scan_files([str(tsx)])
            got = [(f.line, f.rule_id) for f in findings]
            self.assertEqual(
                got,
                [
                    (12, "all-caps-no-tracking"),
                    (13, "clipped-descender-risk"),
                    (14, "centered-cjk-trailing-punct"),
                    (14, "display-heading-loose-leading"),
                    (18, "symmetric-heading-margin"),
                    (19, "br-in-prose-paragraph"),
                    (19, "breakable-number-unit"),
                    (19, "justify-without-hyphens"),
                ],
            )
            by_rule = {f.rule_id: f.message for f in findings}
            self.assertIn("leading-tight", by_rule["display-heading-loose-leading"])
            self.assertNotIn("leading-none", by_rule["display-heading-loose-leading"])
            self.assertIn("0.25em", by_rule["centered-cjk-trailing-punct"])

    def test_markdown_table_cells_cjk_spacing_and_fences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            md = self.write(
                root,
                "guide.md",
                "\n".join([
                    "---",
                    "title: 排版指南V1",
                    "---",
                    "",
                    "| 示例 | 说明 |",
                    "| --- | --- |",
                    "| 排版本身就是结构。 | 表格单元格结尾句号不应误报。 |",
                    "",
                    "已导出 3 个 PNG 文件。",
                    "同时支持导出SVG文件 ， 以及 PDF。",
                    "",
                    "```tsx",
                    "const badInCode = '不检查代码块里的中文ABC ， 以及 64 GB';",
                    "```",
                    "",
                    "这里使用 `行内代码ABC` 也不应误报。",
                ]),
            )
            findings = scan_typography.scan_files([str(md)])
            got = [(f.line, f.rule_id) for f in findings]
            self.assertEqual(
                got,
                [
                    (10, "cjk-punct-extra-space"),
                    (10, "inconsistent-cjk-latin-spacing"),
                ],
            )

            autospace_md = self.write(root, "autospace.md", "浏览器支持CSS自动留白与40ic行宽。\n")
            self.assertEqual(scan_typography.scan_files([str(autospace_md)]), [])
            strict_cfg = scan_typography.ScanConfig(strict_cjk_spacing=True)
            strict_findings = scan_typography.scan_files([str(autospace_md)], strict_cfg)
            self.assertEqual([(f.line, f.rule_id) for f in strict_findings], [(1, "inconsistent-cjk-latin-spacing")])

    def test_ignore_directives_embedded_style_and_cli_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vue = self.write(
                root,
                "Card.vue",
                "\n".join([
                    "<template>",
                    "  <!-- typography: ignore-next-line -->",
                    '  <div class="uppercase">Ignored eyebrow</div>',
                    "  <p>支持 iPhone16 与 128 GB 存储</p>",
                    "</template>",
                    "<style>",
                    "/* typography: ignore-start */",
                    ".raw { text-transform: uppercase; }",
                    "/* typography: ignore-end */",
                    ".active-issue { text-align: justify; }",
                    "</style>",
                ]),
            )
            cfg_file = self.write(
                root,
                "typography.json",
                json.dumps(
                    {
                        "disableRules": ["breakable-number-unit"],
                        "allow": ["iPhone16"],
                        "strictCjkSpacing": True,
                    }
                ),
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = scan_typography.main(["--config", str(cfg_file), "--format", "json", str(vue)])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["findings"][0]["line"], 10)
            self.assertEqual(payload["findings"][0]["rule_id"], "justify-without-hyphens")


if __name__ == "__main__":
    unittest.main()
