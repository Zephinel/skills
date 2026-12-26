#!/usr/bin/env python3
"""Zero-dependency typography scanner for CSS, Tailwind/HTML/JSX templates, and CJK-Latin copy.

Detects mechanical typography defects across stylesheets, component templates, and
Markdown docs: descender clipping risks, rigid pixel leading, uncalibrated web
fonts, CJK-first font stacks, negative tracking on CJK, disabled font kerning,
symmetric heading margins, unhyphenated justified columns, untracked uppercase
labels, loose display leading, unscaled inline code, responsive <br> breaks in
prose, uncompensated centered CJK trailing punctuation, erroneous spaces around
CJK punctuation, inconsistent CJK-Latin spacing, and breakable number-unit pairs.

Usage:
  python3 scan_typography.py <file_or_dir> [...]
  python3 scan_typography.py --strict-cjk-spacing src/ docs/
  python3 scan_typography.py --surface ui --format json src/components/
  python3 scan_typography.py --config typography.json src/
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ALL_SURFACES = ("auto", "prose", "ui", "display")
STYLE_EXTS = {".css", ".scss", ".pcss", ".postcss"}
JSX_LIKE_EXTS = {".tsx", ".jsx"}
TEMPLATE_EXTS = {".html", ".htm", ".tsx", ".jsx", ".vue", ".svelte", ".astro"}
MARKDOWN_EXTS = {".md", ".mdx"}
SUPPORTED_EXTS = STYLE_EXTS | TEMPLATE_EXTS | MARKDOWN_EXTS

DEFAULT_EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    "__pycache__",
    ".venv",
    "venv",
}

ALLOWED_CONFIG_KEYS = {
    "disableRules",
    "excludePaths",
    "allow",
    "strictCjkSpacing",
    "checkMarkdownUnits",
}

DIRECTIVE_RE = re.compile(r"typography:\s*(ignore-next-line|ignore-start|ignore-end)\b")
FENCE_OPEN_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})\s*$")
TABLE_SEP_RE = re.compile(
    r"^\s*\|?(?:\s*:?-{1,}:?\s*\|)+\s*(?::?-{1,}:?\s*\|?)?\s*$|^\s*\|\s*:?-{1,}:?\s*\|\s*$"
)
MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")

CJK_FONT_NAMES = {
    "pingfang sc",
    "pingfang tc",
    "pingfang hk",
    "hiragino sans gb",
    "hiragino kaku gothic pron",
    "microsoft yahei",
    "microsoft jhenghei",
    "noto sans sc",
    "noto sans tc",
    "noto sans cjk sc",
    "noto sans cjk tc",
    "noto serif sc",
    "noto serif tc",
    "noto serif cjk sc",
    "source han sans sc",
    "source han sans cn",
    "source han serif sc",
    "source han serif cn",
    "heiti sc",
    "songti sc",
    "stheiti",
    "simhei",
    "simsun",
    "lxgw wenkai",
    "思源黑体",
    "思源宋体",
    "霞鹜文楷",
    "微软雅黑",
    "苹方",
}

CJK_VAR_NAME_RE = re.compile(
    r"(?:cjk|zh|cn|tc|hk|han|hei|song|kai|pingfang|yahei|wenkai|noto-sans-sc|noto-serif-sc)",
    re.IGNORECASE,
)

GENERIC_FONT_FAMILIES = {
    "serif",
    "sans-serif",
    "monospace",
    "cursive",
    "fantasy",
    "system-ui",
    "ui-serif",
    "ui-sans-serif",
    "ui-monospace",
    "ui-rounded",
    "inherit",
    "initial",
    "unset",
}

LATIN_SYSTEM_FAMILIES = {
    "system-ui",
    "-apple-system",
    "blinkmacsystemfont",
    "ui-sans-serif",
    "ui-serif",
    "ui-monospace",
}

ICON_FONT_RE = re.compile(
    r"(?:icon|icons|iconfont|fontawesome|font-awesome|material-icons|material-symbols|"
    r"lucide|remixicon|codicon|octicons|glyphicons|phosphor|tabler-icons)",
    re.IGNORECASE,
)

CJK_ISOLATED_SELECTOR_RE = re.compile(
    r"(?:lang-switch|lang-btn|lang-menu|lang-picker|locale-switch|locale-picker|locale-btn|"
    r"zh-only|cjk-only|zh-label|cjk-label|hanzi|kanji|\bbutton\b|\.btn\b|"
    r"^(?!.*\b(?:html|body|:root)\b).*(?:\[lang\s*[=~|^$*]*\s*['\"]?zh|:lang\(\s*['\"]?zh))",
    re.IGNORECASE,
)

CJK_SELECTOR_RE = re.compile(
    r":lang\(\s*['\"]?(?:zh|ja|ko)\b|\.(?:cjk|zh|zh-cn|zh-tw|chinese)\b",
    re.IGNORECASE,
)

PROSE_BASE_SELECTOR_RE = re.compile(
    r"^(?:html|body|:root|\.prose|article|\.markdown|\.markdown-body|p)$",
    re.IGNORECASE,
)

HEADING_ONLY_SELECTOR_PART_RE = re.compile(
    r"(?:^|[\s>+~])h[1-6](?:[:.\[#][^\s>+~]*)?$",
    re.IGNORECASE,
)

VOID_HTML_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

TW_DISPLAY_SCALE = {"4xl", "5xl", "6xl", "7xl", "8xl", "9xl"}
TW_ALL_TEXT_SCALES = {"xs", "sm", "base", "lg", "xl", "2xl", "3xl"} | TW_DISPLAY_SCALE

TW_LOOSE_LEADING_CORE_RE = re.compile(r"^leading-(?:normal|relaxed|loose)$")
TW_TIGHT_LEADING_CORE_RE = re.compile(
    r"^(?:leading-none|leading-\[(?:0(?:\.\d+)?|1(?:\.0+)?|1\.0\d|1\.1[0-5]?)\])$"
)
TW_ANY_LEADING_CORE_RE = re.compile(r"^leading-")
TW_OVERFLOW_CLIP_CORE_RE = re.compile(r"^(?:overflow-hidden|overflow-y-hidden|truncate)$")
TW_OVERFLOW_RESET_CORE_RE = re.compile(r"^overflow-(?:visible|auto|scroll|clip|y-visible|y-auto|y-scroll)$")
TW_UPPERCASE_CORE_RE = re.compile(r"^uppercase$")
TW_CASE_RESET_CORE_RE = re.compile(r"^(?:normal-case|lowercase|capitalize)$")
TW_POSITIVE_TRACKING_CORE_RE = re.compile(
    r"^tracking-(?:wide|wider|widest|\[(?:\+)?(?:0*\.\d+|[1-9]\d*(?:\.\d+)?)(?:em|rem|px)\])$"
)
TW_ANY_TRACKING_CORE_RE = re.compile(r"^tracking-")
TW_JUSTIFY_CORE_RE = re.compile(r"^text-justify$")
TW_ALIGN_RESET_CORE_RE = re.compile(r"^text-(?:left|center|right|start|end)$")
TW_HYPHENS_AUTO_CORE_RE = re.compile(r"^hyphens-auto$")
TW_ANY_HYPHENS_CORE_RE = re.compile(r"^hyphens-")
TW_MY_NONZERO_CORE_RE = re.compile(r"^my-(?!0$|0\.0$|auto$|\[0(?:px|rem|em|%)?\]$).+$")
TW_MT_CORE_RE = re.compile(r"^(?:mt|mbs)-(.+)$")
TW_MB_CORE_RE = re.compile(r"^(?:mb|mbe)-(.+)$")

OPTICAL_OFFSET_RE = re.compile(
    r"(?:(?<![\w-])(?:pl|ps)-\S+|"
    r"(?:padding-inline-start|paddingInlineStart|padding-left|paddingLeft)\s*:|"
    r"(?:margin-inline-end|marginInlineEnd|margin-right|marginRight)\s*:\s*['\"]?\s*-|"
    r"(?<![\w-])-(?:mr|me)-\S+|"
    r"(?:text-spacing-trim|textSpacingTrim)\s*:\s*['\"]?(?:trim-all|trim-both|trim-end|space-all)\b|"
    r"(?:hanging-punctuation|hangingPunctuation)\s*:\s*['\"]?[^;}\"']*(?:last|allow-end|force-end)\b)",
    re.IGNORECASE,
)

CJK_TRAIL_PUNCT_RE = re.compile(r"[。！？，；：]\s*$")
CJK_SPACE_BEFORE_PUNCT_RE = re.compile(r"(?<=[^\s|])[ \t]+([，。！？；：、）】》」』])")
CJK_SPACE_AFTER_PUNCT_RE = re.compile(r"([，。！？；：、（【《「『])[ \t]+(?=[^\s|])")
UNSPACED_CJK_LATIN_RE = re.compile(r"[\u4e00-\u9fff][A-Za-z0-9]|[A-Za-z0-9][\u4e00-\u9fff]")
SPACED_CJK_LATIN_RE = re.compile(r"[\u4e00-\u9fff] [A-Za-z0-9]|[A-Za-z0-9] [\u4e00-\u9fff]")
BREAKABLE_UNIT_RE = re.compile(
    r"\b\d+(?:\.\d+)? (?:KB|MB|GB|TB|PB|kB|KiB|MiB|GiB|px|rem|em|ch|ic|vh|vw|ms|Hz|kHz|MHz|GHz|fps|dpi|ppi|mm|cm|km|kg|mg|mL)\b"
)

STYLE_TAG_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)
SCRIPT_OR_CODE_BLOCK_RE = re.compile(
    r"<(script|style|pre|code|svg)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
PARAGRAPH_BLOCK_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
BR_TAG_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
HEADING_BLOCK_RE = re.compile(r"<(h[1-6])\b([^>]*)>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
CLASS_ATTR_RE = re.compile(
    r"""\b(?:class|className)\s*=\s*(?:"([^"]*)"|'([^']*)'|\{\s*`([^`]*)`\s*\}|\{\s*"([^"]*)"\s*\}|\{\s*'([^']*)'\s*\})""",
    re.DOTALL,
)
VISIBLE_ATTR_RE = re.compile(
    r"""\b(?:title|placeholder|aria-label|alt)\s*=\s*(?:"([^"\n]*)"|'([^'\n]*)')"""
)
HTML_ENTITY_NBSP_RE = re.compile(r"&nbsp;|&#160;|&#xA0;", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: str
    surface: str
    rule_id: str
    message: str
    snippet: str


@dataclass
class ScanConfig:
    surface: str = "auto"
    disable_rules: set[str] | None = None
    exclude_paths: list[str] | None = None
    allow: list[str] | None = None
    strict_cjk_spacing: bool = False
    check_markdown_units: bool = False

    def is_rule_enabled(self, rule_id: str) -> bool:
        return not self.disable_rules or rule_id not in self.disable_rules


def load_config(config_path: Path) -> dict[str, Any]:
    def reject_constant(val: str) -> None:
        raise ValueError(f"non-finite JSON constant: {val}")

    raw = json.loads(config_path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    if not isinstance(raw, dict):
        raise ValueError("configuration root must be a JSON object")
    unknown = sorted(set(raw.keys()) - ALLOWED_CONFIG_KEYS)
    if unknown:
        raise ValueError(f"unknown config keys: {', '.join(unknown)}")
    return raw


def line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def collect_ignored_lines(source: str, is_markdown: bool = False) -> set[int]:
    """Collect 1-based line numbers suppressed via typography: ignore-* comments."""
    ignored: set[int] = set()
    in_fence = False
    fence_char = ""
    fence_len = 0
    block_active = False
    lines = source.splitlines()

    for idx, line in enumerate(lines):
        lineno = idx + 1
        if is_markdown:
            if not in_fence:
                m = FENCE_OPEN_RE.match(line)
                if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                    in_fence = True
                    fence_char = m.group(1)[0]
                    fence_len = len(m.group(1))
                    if block_active:
                        ignored.add(lineno)
                    continue
            else:
                m = FENCE_CLOSE_RE.match(line)
                if m and m.group(1)[0] == fence_char and len(m.group(1)) >= fence_len:
                    in_fence = False
                if block_active:
                    ignored.add(lineno)
                continue

        scan_target = line
        if is_markdown and "`" in scan_target:
            scan_target = re.sub(r"`+[^`]*`+", "", scan_target)

        if "<!--" in scan_target or "/*" in scan_target or "//" in scan_target:
            for directive in DIRECTIVE_RE.findall(scan_target):
                if directive == "ignore-start":
                    block_active = True
                    ignored.add(lineno)
                elif directive == "ignore-end":
                    ignored.add(lineno)
                    block_active = False
                elif directive == "ignore-next-line":
                    ignored.add(lineno + 1)

        if block_active:
            ignored.add(lineno)

    return ignored


def mask_preserving_newlines(text: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in text)


def strip_css_comments_keep_lines(css: str) -> str:
    """Replace /* ... */ and // ... comments outside quotes with spaces, keeping line breaks."""
    out: list[str] = []
    n = len(css)
    i = 0
    while i < n:
        ch = css[i]
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                out.append(css[i])
                if css[i] == "\\" and i + 1 < n:
                    i += 1
                    out.append(css[i])
                elif css[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if css.startswith("/*", i):
            end = css.find("*/", i + 2)
            if end == -1:
                out.append(mask_preserving_newlines(css[i:]))
                break
            out.append(mask_preserving_newlines(css[i : end + 2]))
            i = end + 2
            continue
        if css.startswith("//", i):
            nl = css.find("\n", i + 2)
            if nl == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (nl - i))
            i = nl
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_css_length_px(value: str) -> float | None:
    val = value.strip().lower()
    m = re.match(r"^(-?\d+(?:\.\d+)?)(px|rem|em)$", val)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2)
    return num if unit == "px" else num * 16.0


def parse_line_height_ratio(lh_raw: str, fs_px: float | None) -> tuple[float | None, bool]:
    """Return (effective_ratio, is_fixed_px)."""
    parts = lh_raw.strip().lower().split()
    if not parts:
        return None, False
    val = parts[0]
    if re.match(r"^\d+(?:\.\d+)?$", val):
        return float(val), False
    m_pct = re.match(r"^(\d+(?:\.\d+)?)%$", val)
    if m_pct:
        return float(m_pct.group(1)) / 100.0, False
    m_em = re.match(r"^(\d+(?:\.\d+)?)em$", val)
    if m_em:
        return float(m_em.group(1)), False
    m_px = re.match(r"^(\d+(?:\.\d+)?)px$", val)
    if m_px:
        px_val = float(m_px.group(1))
        ratio = (px_val / fs_px) if (fs_px and fs_px > 0) else None
        return ratio, True
    return None, False


def resolve_nested_selector(parent: str, child: str) -> str:
    if not parent:
        return child
    if child.startswith("@"):
        return parent
    parent_parts = [p.strip() for p in parent.split(",") if p.strip()]
    child_parts = [c.strip() for c in child.split(",") if c.strip()]
    combined: list[str] = []
    for p in parent_parts:
        for c in child_parts:
            if "&" in c:
                combined.append(c.replace("&", p))
            else:
                combined.append(f"{p} {c}")
    return ", ".join(combined) if combined else child


def mask_nested_css_blocks(body: str) -> str:
    """Mask nested selector/{...} sub-blocks inside a CSS/SCSS block while preserving top-level declarations and lines."""
    chars = list(body)
    n = len(body)
    i = 0
    stmt_start = 0
    while i < n:
        ch = body[i]
        if ch in ('"', "'"):
            quote = ch
            i += 1
            while i < n:
                if body[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if body[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == ";":
            stmt_start = i + 1
            i += 1
            continue
        if ch == "{":
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                c = body[j]
                if c in ('"', "'"):
                    q = c
                    j += 1
                    while j < n:
                        if body[j] == "\\" and j + 1 < n:
                            j += 2
                            continue
                        if body[j] == q:
                            j += 1
                            break
                        j += 1
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            end_idx = min(j + 1, n)
            for k in range(stmt_start, end_idx):
                if chars[k] != "\n":
                    chars[k] = " "
            i = end_idx
            stmt_start = i
            continue
        i += 1
    return "".join(chars)


def iter_css_blocks(clean_css: str) -> list[tuple[str, int, str, int]]:
    """Return list of (resolved_selector_or_at_rule, header_line, own_body, body_start_offset) for CSS/SCSS blocks."""
    results: list[tuple[str, int, str, int]] = []
    n = len(clean_css)

    def walk(start: int, end: int, parent_selector: str = "") -> None:
        i = start
        header_start = start
        while i < end:
            ch = clean_css[i]
            if ch in ('"', "'"):
                quote = ch
                i += 1
                while i < end:
                    if clean_css[i] == "\\" and i + 1 < end:
                        i += 2
                        continue
                    if clean_css[i] == quote:
                        i += 1
                        break
                    i += 1
                continue
            if ch == ";":
                header_start = i + 1
                i += 1
                continue
            if ch == "{":
                header_raw = clean_css[header_start:i]
                header = header_raw.strip()
                lead_ws = len(header_raw) - len(header_raw.lstrip())
                header_line = line_number_at(clean_css, header_start + lead_ws)
                depth = 1
                j = i + 1
                has_nested_brace = False
                while j < end and depth > 0:
                    c = clean_css[j]
                    if c in ('"', "'"):
                        q = c
                        j += 1
                        while j < end:
                            if clean_css[j] == "\\" and j + 1 < end:
                                j += 2
                                continue
                            if clean_css[j] == q:
                                j += 1
                                break
                            j += 1
                        continue
                    if c == "{":
                        depth += 1
                        has_nested_brace = True
                    elif c == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                body_start = i + 1
                body_end = j
                low_header = header.lower()

                if low_header.startswith(("@keyframes", "@-webkit-keyframes")):
                    i = j + 1
                    header_start = i
                    continue

                if low_header.startswith(("@media", "@supports", "@layer", "@container", "@scope", "@starting-style")):
                    raw_body = clean_css[body_start:body_end]
                    own_body = mask_nested_css_blocks(raw_body) if has_nested_brace else raw_body
                    if parent_selector and ":" in own_body:
                        results.append((parent_selector, header_line, own_body, body_start))
                    if has_nested_brace:
                        walk(body_start, body_end, parent_selector=parent_selector)
                elif low_header.startswith("@font-face"):
                    results.append((header, header_line, clean_css[body_start:body_end], body_start))
                else:
                    resolved = resolve_nested_selector(parent_selector, header)
                    raw_body = clean_css[body_start:body_end]
                    if has_nested_brace:
                        own_body = mask_nested_css_blocks(raw_body)
                        if ":" in own_body:
                            results.append((resolved, header_line, own_body, body_start))
                        walk(body_start, body_end, parent_selector=resolved)
                    else:
                        results.append((resolved, header_line, raw_body, body_start))

                i = j + 1
                header_start = i
                continue
            i += 1

    walk(0, n)
    return results


def parse_declarations(clean_css: str, body: str, body_offset: int) -> list[tuple[str, str, int]]:
    """Return list of (prop_lower, value, line_no) inside a CSS declaration body."""
    decls: list[tuple[str, str, int]] = []
    parts: list[tuple[str, int]] = []
    cur_start = 0
    in_quote = ""
    paren_depth = 0
    idx = 0
    n = len(body)
    while idx < n:
        ch = body[idx]
        if in_quote:
            if ch == "\\" and idx + 1 < n:
                idx += 2
                continue
            if ch == in_quote:
                in_quote = ""
            idx += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
        elif ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        elif ch == ";" and paren_depth == 0:
            parts.append((body[cur_start:idx], cur_start))
            cur_start = idx + 1
        idx += 1
    if cur_start < n:
        parts.append((body[cur_start:], cur_start))

    for raw_decl, rel_off in parts:
        stripped = raw_decl.strip()
        if not stripped or ":" not in stripped:
            continue
        colon = stripped.find(":")
        prop = stripped[:colon].strip().lower()
        val = stripped[colon + 1 :].strip()
        val = re.sub(r"\s*!important\s*$", "", val, flags=re.IGNORECASE)
        lead = len(raw_decl) - len(raw_decl.lstrip())
        lineno = line_number_at(clean_css, body_offset + rel_off + lead)
        decls.append((prop, val, lineno))
    return decls


def infer_css_surface(selector: str, forced_surface: str) -> str:
    if forced_surface != "auto":
        return forced_surface
    low = selector.lower()
    if re.search(r"\bh[1-3]\b|hero|display|banner|headline|uppercase|eyebrow", low):
        return "display"
    if re.search(r"prose|article|markdown|content|\bp\b|blockquote", low):
        return "prose"
    return "ui"


def split_font_families(val: str) -> list[str]:
    families: list[str] = []
    buf: list[str] = []
    quote = ""
    paren_depth = 0
    for ch in val:
        if quote:
            if ch == quote:
                quote = ""
            else:
                buf.append(ch)
            continue
        if ch in ('"', "'"):
            quote = ch
            continue
        if ch == "(":
            paren_depth += 1
            buf.append(ch)
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            buf.append(ch)
            continue
        if ch == "," and paren_depth == 0:
            item = "".join(buf).strip()
            if item:
                families.append(item)
            buf = []
            continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        families.append(tail)
    return families


def normalize_font_name(raw: str) -> str:
    return raw.strip().strip("\"'").strip().lower()


def is_cjk_family_token(fam: str) -> bool:
    if fam in CJK_FONT_NAMES:
        return True
    if fam.startswith("var(") and CJK_VAR_NAME_RE.search(fam):
        return True
    return False


def is_latin_family_token(fam: str) -> bool:
    if is_cjk_family_token(fam):
        return False
    if fam in LATIN_SYSTEM_FAMILIES:
        return True
    if fam in GENERIC_FONT_FAMILIES:
        return False
    if fam.startswith("var("):
        return not bool(CJK_VAR_NAME_RE.search(fam))
    return True


def is_inline_code_selector(selector: str) -> bool:
    for part in selector.split(","):
        s = part.strip().lower()
        if not s:
            continue
        if s.endswith("code") and "pre code" not in s and "pre > code" not in s and "pre>code" not in s:
            if any(tok in s for tok in (":not(pre)", "p ", "p>", "li ", "li>", ".prose", "article", "td ")):
                return True
    return False


def is_heading_selector(selector: str) -> bool:
    parts = [p.strip() for p in selector.split(",") if p.strip()]
    if not parts:
        return False
    return all(bool(HEADING_ONLY_SELECTOR_PART_RE.search(p)) for p in parts)


def is_zero_or_auto_margin(token: str) -> bool:
    low = token.strip().lower()
    if low in {"auto", "0", "inherit", "initial", "unset", "revert"}:
        return True
    return bool(re.match(r"^-?0(?:\.0+)?(?:px|rem|em|%|vh|vw|ch|ic)?$", low))


def normalize_margin_token(token: str) -> tuple[str, float | None]:
    low = token.strip().lower()
    px = parse_css_length_px(low)
    return low, px


def extract_heading_vertical_margins(decls: list[tuple[str, str, int]]) -> tuple[str | None, str | None, int | None]:
    """Return (top_token, bottom_token, line_no) for vertical margins declared on a block."""
    top: str | None = None
    bottom: str | None = None
    report_line: int | None = None

    for prop, val, ln in decls:
        tokens = val.strip().split()
        if not tokens:
            continue
        if prop == "margin":
            if len(tokens) == 1:
                top = bottom = tokens[0]
            elif len(tokens) == 2:
                top = bottom = tokens[0]
            elif len(tokens) >= 3:
                top, bottom = tokens[0], tokens[2]
            report_line = ln
        elif prop == "margin-block":
            if len(tokens) == 1:
                top = bottom = tokens[0]
            else:
                top, bottom = tokens[0], tokens[1]
            report_line = ln
        elif prop in ("margin-top", "margin-block-start"):
            top = tokens[0]
            report_line = ln
        elif prop in ("margin-bottom", "margin-block-end"):
            bottom = tokens[0]
            report_line = ln

    return top, bottom, report_line


def is_family_calibrated(
    fam_norm: str,
    calibrated_families: set[str],
    declared_stacks: list[list[str]],
) -> bool:
    if fam_norm in calibrated_families:
        return True
    compact = re.sub(r"[\s_-]+", "", fam_norm)
    for cal in calibrated_families:
        cal_compact = re.sub(r"[\s_-]+", "", cal)
        if cal_compact in {f"{compact}fallback", f"fallback{compact}"}:
            return True
        if cal.startswith(fam_norm) and "fallback" in cal:
            return True
    for stack in declared_stacks:
        if fam_norm in stack:
            idx = stack.index(fam_norm)
            if any(later in calibrated_families for later in stack[idx + 1 :]):
                return True
    return False


def scan_css_text(
    css_source: str,
    file_label: str,
    raw_lines: list[str],
    ignored_lines: set[int],
    config: ScanConfig,
    line_offset: int = 0,
) -> list[Finding]:
    findings: list[Finding] = []
    clean = strip_css_comments_keep_lines(css_source)
    blocks = iter_css_blocks(clean)

    swapping_webfonts: dict[str, tuple[int, str]] = {}
    calibrated_families: set[str] = set()
    declared_stacks: list[list[str]] = []
    prose_base_px: float | None = None

    for header, _hline, body, body_offset in blocks:
        if header.lower().startswith("@font-face"):
            continue
        for part in header.split(","):
            if PROSE_BASE_SELECTOR_RE.match(part.strip()):
                for prop, val, _ln in parse_declarations(clean, body, body_offset):
                    if prop == "font-size":
                        px = parse_css_length_px(val)
                        if px is not None and px > 0:
                            prose_base_px = px

    def emit(lineno: int, severity: str, surface: str, rule_id: str, message: str) -> None:
        real_line = lineno + line_offset
        if real_line in ignored_lines or not config.is_rule_enabled(rule_id):
            return
        snippet = raw_lines[real_line - 1].strip() if 1 <= real_line <= len(raw_lines) else ""
        if config.allow and any(token in snippet for token in config.allow):
            return
        findings.append(
            Finding(
                file=file_label,
                line=real_line,
                severity=severity,
                surface=surface,
                rule_id=rule_id,
                message=message,
                snippet=snippet,
            )
        )

    for header, header_line, body, body_offset in blocks:
        decls = parse_declarations(clean, body, body_offset)
        prop_map: dict[str, tuple[str, int]] = {}
        for prop, val, ln in decls:
            prop_map[prop] = (val, ln)

        if header.lower().startswith("@font-face"):
            fam_raw, _ = prop_map.get("font-family", ("webfont", header_line))
            fam_norm = normalize_font_name(fam_raw)
            if any(p in prop_map for p in ("size-adjust", "ascent-override", "descent-override")):
                calibrated_families.add(fam_norm)
            src_val, _ = prop_map.get("src", ("", header_line))
            if "url(" in src_val.lower() and "data:" not in src_val.lower():
                if "font-display" not in prop_map:
                    emit(
                        header_line,
                        "P1",
                        "prose" if config.surface == "auto" else config.surface,
                        "uncalibrated-webfont",
                        "Custom @font-face lacks font-display (set swap or optional explicitly).",
                    )
                else:
                    disp_val = prop_map["font-display"][0].strip().lower()
                    if disp_val != "optional" and not ICON_FONT_RE.search(fam_norm):
                        swapping_webfonts.setdefault(fam_norm, (header_line, fam_raw))
            continue

        surface = infer_css_surface(header, config.surface)
        fs_px = parse_css_length_px(prop_map["font-size"][0]) if "font-size" in prop_map else None
        is_display_block = surface == "display" or (fs_px is not None and fs_px >= 32.0)

        # 1. Descender clipping & rigid pixel line-height
        if "line-height" in prop_map:
            lh_val, lh_line = prop_map["line-height"]
            ratio, is_px = parse_line_height_ratio(lh_val, fs_px)
            has_overflow_clip = any(
                prop in prop_map and "hidden" in prop_map[prop][0].lower()
                for prop in ("overflow", "overflow-y", "overflow-block")
            )
            min_px_ratio = 1.0 if is_display_block else 1.15
            if has_overflow_clip and ratio is not None and ratio <= 1.15:
                emit(
                    lh_line,
                    "P0",
                    surface,
                    "clipped-descender-risk",
                    "Tight line-height (<= 1.15) with overflow: hidden clips g, y, p, q, and j descenders.",
                )
            elif is_px and ratio is not None and ratio < min_px_ratio:
                emit(
                    lh_line,
                    "P1",
                    surface,
                    "fixed-px-line-height",
                    f"Fixed pixel line-height is below {min_px_ratio:.2f}x font-size. Use unitless line-height so text scales safely.",
                )

            if fs_px is not None and fs_px >= 32.0 and ratio is not None and ratio >= 1.4:
                emit(
                    lh_line,
                    "P2",
                    "display" if config.surface == "auto" else config.surface,
                    "display-heading-loose-leading",
                    "Display text (>= 32px) uses loose line-height (>= 1.4). Tighten display leading to 1.05-1.25.",
                )

        # 2. CJK font listed before Latin font
        if "font-family" in prop_map:
            ff_val, ff_line = prop_map["font-family"]
            fams = [normalize_font_name(f) for f in split_font_families(ff_val) if f.strip()]
            declared_stacks.append(fams)
            first_cjk_idx = next((idx for idx, f in enumerate(fams) if is_cjk_family_token(f)), None)
            if first_cjk_idx is not None:
                has_preceding_latin = any(is_latin_family_token(f) for f in fams[:first_cjk_idx])
                if not has_preceding_latin:
                    has_later_latin = any(is_latin_family_token(f) for f in fams[first_cjk_idx + 1 :])
                    is_isolated_cjk = bool(CJK_ISOLATED_SELECTOR_RE.search(header))
                    if has_later_latin or not is_isolated_cjk:
                        emit(
                            ff_line,
                            "P1",
                            surface,
                            "cjk-first-font-stack",
                            "CJK font appears before Latin UI fonts in font-family and overrides paired Latin glyphs.",
                        )

        # 3. Negative tracking on CJK selectors
        if "letter-spacing" in prop_map and CJK_SELECTOR_RE.search(header):
            ls_val, ls_line = prop_map["letter-spacing"]
            m_neg = re.match(r"^(-\d*\.?\d+)(?:px|em|rem)$", ls_val.strip().lower())
            if m_neg and float(m_neg.group(1)) < 0:
                emit(
                    ls_line,
                    "P1",
                    surface,
                    "negative-tracking-on-cjk",
                    "Negative letter-spacing on CJK text crowds square Han glyphs.",
                )

        # 4. Disabled font kerning
        if "font-kerning" in prop_map and prop_map["font-kerning"][0].strip().lower() == "none":
            emit(
                prop_map["font-kerning"][1],
                "P2",
                surface,
                "disabled-font-kerning",
                "font-kerning: none disables pair adjustments on letter combinations like AV and To.",
            )

        # 5. Symmetric vertical margins on headings
        if is_heading_selector(header):
            m_top, m_bottom, m_line = extract_heading_vertical_margins(decls)
            if m_top and m_bottom and m_line and not is_zero_or_auto_margin(m_top) and not is_zero_or_auto_margin(m_bottom):
                top_norm, top_px = normalize_margin_token(m_top)
                bot_norm, bot_px = normalize_margin_token(m_bottom)
                is_equal = (top_norm == bot_norm) or (
                    top_px is not None and bot_px is not None and top_px > 0 and abs(top_px - bot_px) < 1e-6
                )
                if is_equal:
                    emit(
                        m_line,
                        "P2",
                        surface,
                        "symmetric-heading-margin",
                        "Heading uses equal top and bottom margins. Use wider top space and tighter bottom space for proximity.",
                    )

        # 6. Justified text without hyphenation
        if "text-align" in prop_map and prop_map["text-align"][0].strip().lower() == "justify":
            ta_line = prop_map["text-align"][1]
            hyphens_val = prop_map.get("hyphens", prop_map.get("-webkit-hyphens", ("", ta_line)))[0].strip().lower()
            if hyphens_val != "auto":
                emit(
                    ta_line,
                    "P1",
                    "prose" if config.surface == "auto" else config.surface,
                    "justify-without-hyphens",
                    "text-align: justify without hyphens: auto creates wide word-gap rivers in narrow columns.",
                )

        # 7. All-caps without positive letter-spacing
        if "text-transform" in prop_map and prop_map["text-transform"][0].strip().lower() == "uppercase":
            tt_line = prop_map["text-transform"][1]
            ls_raw = prop_map.get("letter-spacing", ("", tt_line))[0].strip().lower()
            m_ls = re.match(r"^(-?\d*\.?\d+)(?:px|em|rem)$", ls_raw)
            if not m_ls or float(m_ls.group(1)) <= 0:
                emit(
                    tt_line,
                    "P2",
                    "display" if config.surface == "auto" else config.surface,
                    "all-caps-no-tracking",
                    "Uppercase text lacks positive letter-spacing (add +0.05em to +0.1em tracking).",
                )

        # 8. Unscaled inline code in prose
        if "font-size" in prop_map and is_inline_code_selector(header):
            fs_raw, fs_line = prop_map["font-size"]
            fs_norm = fs_raw.strip().lower()
            is_unscaled_rel = fs_norm in {"1em", "100%", "inherit"} or (
                fs_norm == "1rem" and (prose_base_px is None or prose_base_px <= 16.0)
            )
            is_unscaled_abs = (
                fs_px is not None
                and prose_base_px is not None
                and fs_px >= prose_base_px * 0.96
            )
            if is_unscaled_rel or is_unscaled_abs:
                emit(
                    fs_line,
                    "P2",
                    "prose" if config.surface == "auto" else config.surface,
                    "inline-code-unscaled",
                    "Inline code matches full prose font-size. Scale inline monospace down to ~0.875em-0.92em.",
                )

    for fam_norm, (first_line, fam_raw) in swapping_webfonts.items():
        if not is_family_calibrated(fam_norm, calibrated_families, declared_stacks):
            emit(
                first_line,
                "P1",
                "prose" if config.surface == "auto" else config.surface,
                "uncalibrated-webfont",
                f"Web font {fam_raw} has no fallback @font-face with size-adjust/ascent-override to reduce CLS.",
            )

    return findings


def strip_template_comments_keep_lines(source: str) -> str:
    source = re.sub(r"<!--.*?-->", lambda m: mask_preserving_newlines(m.group(0)), source, flags=re.DOTALL)
    source = re.sub(r"\{\s*/\*.*?\*/\s*\}", lambda m: mask_preserving_newlines(m.group(0)), source, flags=re.DOTALL)
    return source


def strip_tags_to_text(fragment: str) -> str:
    no_tags = re.sub(r"<[^>]+>", "", fragment)
    no_expr = re.sub(r"\{[^{}]*\}", "", no_tags)
    no_nbsp = HTML_ENTITY_NBSP_RE.sub("\u00a0", no_expr)
    return no_nbsp.strip()


def split_tailwind_variant_and_core(token: str) -> tuple[str, str]:
    """Split a Tailwind utility into (variant_prefix, core_utility) ignoring colons inside [...]."""
    bracket_depth = 0
    last_colon = -1
    for idx, ch in enumerate(token):
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == ":" and bracket_depth == 0:
            last_colon = idx
    prefix = token[: last_colon + 1] if last_colon != -1 else ""
    core = token[last_colon + 1 :]
    if core.startswith("!"):
        core = core[1:]
    return prefix, core


def split_slash_outside_brackets(core: str) -> tuple[str, str | None]:
    bracket_depth = 0
    for idx, ch in enumerate(core):
        if ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1
        elif ch == "/" and bracket_depth == 0:
            return core[:idx], core[idx + 1 :]
    return core, None


def is_tw_display_text_base(text_core_no_slash: str) -> bool:
    if not text_core_no_slash.startswith("text-"):
        return False
    rest = text_core_no_slash[5:]
    if rest in TW_DISPLAY_SCALE:
        return True
    m_arb = re.match(r"^\[(\d+(?:\.\d+)?)(px|rem|em)\]$", rest)
    if m_arb:
        num = float(m_arb.group(1))
        unit = m_arb.group(2)
        px = num if unit == "px" else num * 16.0
        return px >= 32.0
    return False


def is_tw_font_size_base(text_core_no_slash: str) -> bool:
    if not text_core_no_slash.startswith("text-"):
        return False
    rest = text_core_no_slash[5:]
    if rest in TW_ALL_TEXT_SCALES:
        return True
    return bool(re.match(r"^\[\d+(?:\.\d+)?(?:px|rem|em)\]$", rest))


def classify_tw_slash_leading(lh_part: str) -> str | None:
    """Classify Tailwind slash leading suffix ('text-5xl/relaxed', 'text-xs/none') as 'tight', 'loose', or 'other'."""
    if not lh_part:
        return None
    if lh_part == "none":
        return "tight"
    if lh_part in {"normal", "relaxed", "loose"}:
        return "loose"
    if lh_part in {"tight", "snug"}:
        return "other"
    m_arb = re.match(r"^\[(\d+(?:\.\d+)?)\]$", lh_part)
    if m_arb:
        val = float(m_arb.group(1))
        if val <= 1.15:
            return "tight"
        if val >= 1.4:
            return "loose"
        return "other"
    return "other"


def analyze_tailwind_classes(
    tokens: list[str],
    is_heading_tag: bool = False,
) -> set[str]:
    """Return set of triggered Tailwind rule_ids for one element's class list, grouped by variant prefix."""
    by_prefix: dict[str, list[str]] = {}
    for tok in tokens:
        if not tok:
            continue
        prefix, core = split_tailwind_variant_and_core(tok)
        if core:
            by_prefix.setdefault(prefix, []).append(core)

    if not by_prefix:
        return set()

    base_cores = by_prefix.get("", [])
    triggered: set[str] = set()

    for prefix, cores in by_prefix.items():
        has_display_size = False
        has_any_font_size = False
        has_tight_leading = False
        has_loose_leading = False
        has_any_leading = False

        for c in cores:
            base_part, slash_lh = split_slash_outside_brackets(c)
            if is_tw_font_size_base(base_part):
                has_any_font_size = True
                if is_tw_display_text_base(base_part):
                    has_display_size = True
                if slash_lh is not None:
                    has_any_leading = True
                    lh_kind = classify_tw_slash_leading(slash_lh)
                    if lh_kind == "tight":
                        has_tight_leading = True
                    elif lh_kind == "loose":
                        has_loose_leading = True
            if TW_ANY_LEADING_CORE_RE.match(c):
                has_any_leading = True
                if TW_TIGHT_LEADING_CORE_RE.match(c):
                    has_tight_leading = True
                elif TW_LOOSE_LEADING_CORE_RE.match(c):
                    has_loose_leading = True

        # Effective overflow / uppercase / tracking / align / hyphens with base inheritance when not overridden
        overrides_overflow = any(
            TW_OVERFLOW_CLIP_CORE_RE.match(c) or TW_OVERFLOW_RESET_CORE_RE.match(c) for c in cores
        )
        eff_overflow_clip = any(TW_OVERFLOW_CLIP_CORE_RE.match(c) for c in cores) or (
            prefix != "" and not overrides_overflow and any(TW_OVERFLOW_CLIP_CORE_RE.match(c) for c in base_cores)
        )

        eff_tight_leading = has_tight_leading
        if prefix != "" and not has_any_leading and not has_any_font_size:
            for bc in base_cores:
                b_part, b_slash = split_slash_outside_brackets(bc)
                if TW_TIGHT_LEADING_CORE_RE.match(bc) or (
                    is_tw_font_size_base(b_part) and b_slash is not None and classify_tw_slash_leading(b_slash) == "tight"
                ):
                    eff_tight_leading = True

        if eff_tight_leading and eff_overflow_clip:
            triggered.add("clipped-descender-risk")

        if has_display_size and has_loose_leading:
            triggered.add("display-heading-loose-leading")

        has_uppercase = any(TW_UPPERCASE_CORE_RE.match(c) for c in cores)
        overrides_tracking = any(TW_ANY_TRACKING_CORE_RE.match(c) for c in cores)
        eff_positive_tracking = any(TW_POSITIVE_TRACKING_CORE_RE.match(c) for c in cores) or (
            prefix != "" and not overrides_tracking and any(TW_POSITIVE_TRACKING_CORE_RE.match(c) for c in base_cores)
        )
        if has_uppercase and not eff_positive_tracking:
            triggered.add("all-caps-no-tracking")

        has_justify = any(TW_JUSTIFY_CORE_RE.match(c) for c in cores)
        overrides_hyphens = any(TW_ANY_HYPHENS_CORE_RE.match(c) for c in cores)
        eff_hyphens_auto = any(TW_HYPHENS_AUTO_CORE_RE.match(c) for c in cores) or (
            prefix != "" and not overrides_hyphens and any(TW_HYPHENS_AUTO_CORE_RE.match(c) for c in base_cores)
        )
        if has_justify and not eff_hyphens_auto:
            triggered.add("justify-without-hyphens")

        if is_heading_tag:
            mt_vals = [m.group(1) for c in cores if (m := TW_MT_CORE_RE.match(c))]
            mb_vals = [m.group(1) for c in cores if (m := TW_MB_CORE_RE.match(c))]
            has_my_nonzero = any(TW_MY_NONZERO_CORE_RE.match(c) for c in cores)
            if has_my_nonzero and not mt_vals and not mb_vals:
                triggered.add("symmetric-heading-margin")
            elif mt_vals and mb_vals:
                last_mt, last_mb = mt_vals[-1], mb_vals[-1]
                if last_mt == last_mb and last_mt not in {"0", "0.0", "auto", "[0]", "[0px]", "[0rem]", "[0em]"}:
                    triggered.add("symmetric-heading-margin")

    return triggered


def _skip_js_string_or_comment(text: str, pos: int, limit: int) -> int:
    ch = text[pos]
    if ch in ('"', "'", "`"):
        quote = ch
        i = pos + 1
        while i < limit:
            if text[i] == "\\" and i + 1 < limit:
                i += 2
                continue
            if quote == "`" and text.startswith("${", i):
                brace_depth = 1
                i += 2
                while i < limit and brace_depth > 0:
                    if text[i] in ('"', "'", "`") or text.startswith(("//", "/*"), i):
                        i = _skip_js_string_or_comment(text, i, limit)
                        continue
                    if text[i] == "{":
                        brace_depth += 1
                    elif text[i] == "}":
                        brace_depth -= 1
                    i += 1
                continue
            if text[i] == quote:
                return i + 1
            i += 1
        return limit
    if text.startswith("//", pos):
        nl = text.find("\n", pos + 2)
        return limit if nl == -1 or nl >= limit else nl + 1
    if text.startswith("/*", pos):
        end = text.find("*/", pos + 2)
        return limit if end == -1 or end + 2 > limit else end + 2
    return pos + 1


JSX_STARTER_KEYWORDS = {"return", "yield", "throw", "case", "else", "do", "default"}


def _is_valid_root_jsx_position(text: str, pos: int) -> bool:
    """Return True when '<' at pos can start a root JSX expression rather than a TS generic or '<' comparison."""
    i = pos - 1
    while i >= 0 and text[i].isspace():
        i -= 1
    if i < 0:
        return True
    prev = text[i]
    if prev in {"(", "[", "{", "=", ">", ",", ";", "?", ":", "&", "|", "!"}:
        return True
    if prev.isalnum() or prev in {"_", "$"}:
        end_w = i + 1
        while i >= 0 and (text[i].isalnum() or text[i] in {"_", "$"}):
            i -= 1
        word = text[i + 1 : end_w]
        return word in JSX_STARTER_KEYWORDS
    return False


def _try_parse_jsx_tag(text: str, pos: int, limit: int, jsx_depth: int) -> tuple[str, str, int, bool] | None:
    """At text[pos] == '<', return (kind, tag_name_lower, end_pos, self_closing) if valid JSX/HTML tag, else None."""
    if pos + 1 >= limit:
        return None
    if jsx_depth == 0 and not _is_valid_root_jsx_position(text, pos):
        return None

    nxt = text[pos + 1]
    # Fragment <> or </>
    if nxt == ">":
        return ("open", "", pos + 2, False)
    if text.startswith("</>", pos):
        return ("close", "", pos + 3, False)

    if nxt == "/":
        m_close = re.match(r"^</\s*([A-Za-z_$][A-Za-z0-9_$.:-]*)\s*>", text[pos:limit])
        if not m_close:
            return None
        return ("close", m_close.group(1).lower(), pos + m_close.end(), False)

    if not (nxt.isalpha() or nxt in {"_", "$"}):
        return None

    m_name = re.match(r"^<([A-Za-z_$][A-Za-z0-9_$.:-]*)", text[pos:limit])
    if not m_name:
        return None
    tag_name = m_name.group(1)
    i = pos + m_name.end()
    if i < limit and not (text[i].isspace() or text[i] in {">", "/"}):
        return None

    brace_depth = 0
    unquoted_header_chars: list[str] = []
    while i < limit:
        ch = text[i]
        if ch in ('"', "'", "`") and (brace_depth > 0 or ch in ('"', "'")):
            i = _skip_js_string_or_comment(text, i, limit)
            if brace_depth == 0:
                unquoted_header_chars.append(" ")
            continue
        if brace_depth > 0 and text.startswith(("//", "/*"), i):
            i = _skip_js_string_or_comment(text, i, limit)
            continue
        if ch == "{":
            brace_depth += 1
            if brace_depth == 1:
                unquoted_header_chars.append(" ")
            i += 1
            continue
        if ch == "}":
            if brace_depth == 0:
                return None
            brace_depth -= 1
            i += 1
            continue
        if brace_depth == 0:
            # Disallow bare TS generic punctuation or nested '<' inside tag headers
            if ch in {",", ";", "|", "&", "?", "<"}:
                return None
            if ch == "=" and i + 1 < limit and text[i + 1] == ">":
                return None
            if ch == "/" and i + 1 < limit and text[i + 1] == ">":
                header_plain = "".join(unquoted_header_chars)
                if re.search(r"(?<![\w-])extends(?![\w-])(?!\s*=)", header_plain):
                    return None
                return ("open", tag_name.lower(), i + 2, True)
            if ch == ">":
                header_plain = "".join(unquoted_header_chars)
                if re.search(r"(?<![\w-])extends(?![\w-])(?!\s*=)", header_plain):
                    return None
                is_void = tag_name.lower() in VOID_HTML_TAGS and tag_name[0].islower()
                return ("open", tag_name.lower(), i + 1, is_void)
            unquoted_header_chars.append(ch)
        i += 1
    return None


def extract_jsx_or_html_visible_text(no_scripts: str, is_jsx_like: bool) -> list[tuple[int, str]]:
    """Extract visible text lines inside genuine HTML/JSX element bodies, skipping TS generics and JS logic."""
    if not is_jsx_like:
        segments: list[tuple[int, str]] = []
        for m_txt in re.finditer(r">([^<>]+)<", no_scripts):
            raw_chunk = m_txt.group(1)
            base_line = line_number_at(no_scripts, m_txt.start(1))
            for offset_idx, chunk_line in enumerate(raw_chunk.splitlines()):
                cleaned = HTML_ENTITY_NBSP_RE.sub("\u00a0", re.sub(r"\{[^{}]*\}", " ", chunk_line)).strip()
                if cleaned:
                    segments.append((base_line + offset_idx, cleaned))
        return segments

    segments = []
    n = len(no_scripts)

    def scan_range(start: int, limit: int, initial_jsx_depth: int) -> int:
        i = start
        jsx_depth = initial_jsx_depth
        text_buf: list[str] = []
        text_start_offset: int | None = None

        def flush_text() -> None:
            nonlocal text_start_offset
            if not text_buf or text_start_offset is None:
                text_buf.clear()
                text_start_offset = None
                return
            chunk = "".join(text_buf)
            base_line = line_number_at(no_scripts, text_start_offset)
            for off_idx, ln_str in enumerate(chunk.splitlines()):
                cleaned = HTML_ENTITY_NBSP_RE.sub("\u00a0", ln_str).strip()
                if cleaned:
                    segments.append((base_line + off_idx, cleaned))
            text_buf.clear()
            text_start_offset = None

        while i < limit:
            ch = no_scripts[i]
            if jsx_depth == 0:
                if ch in ('"', "'", "`") or no_scripts.startswith(("//", "/*"), i):
                    i = _skip_js_string_or_comment(no_scripts, i, limit)
                    continue
                if ch == "<":
                    parsed = _try_parse_jsx_tag(no_scripts, i, limit, jsx_depth=0)
                    if parsed is not None:
                        kind, _tname, end_pos, self_closing = parsed
                        if kind == "open" and not self_closing:
                            jsx_depth = 1
                        i = end_pos
                        continue
                i += 1
                continue

            # Inside JSX children (jsx_depth > 0)
            if ch == "{":
                flush_text()
                # Find matching '}' and recursively scan inside the JS expression for nested JSX
                b_depth = 1
                j = i + 1
                while j < limit and b_depth > 0:
                    if no_scripts[j] in ('"', "'", "`") or no_scripts.startswith(("//", "/*"), j):
                        j = _skip_js_string_or_comment(no_scripts, j, limit)
                        continue
                    if no_scripts[j] == "{":
                        b_depth += 1
                    elif no_scripts[j] == "}":
                        b_depth -= 1
                        if b_depth == 0:
                            break
                    j += 1
                scan_range(i + 1, j, initial_jsx_depth=0)
                i = min(j + 1, limit)
                continue

            if ch == "<":
                parsed = _try_parse_jsx_tag(no_scripts, i, limit, jsx_depth=jsx_depth)
                if parsed is not None:
                    flush_text()
                    kind, _tname, end_pos, self_closing = parsed
                    if kind == "open":
                        if not self_closing:
                            jsx_depth += 1
                    elif kind == "close":
                        jsx_depth = max(0, jsx_depth - 1)
                    i = end_pos
                    continue

            if text_start_offset is None:
                text_start_offset = i
            text_buf.append(ch)
            i += 1

        flush_text()
        return i

    scan_range(0, n, initial_jsx_depth=0)
    return segments


def scan_copy_lines(
    segments: list[tuple[int, str]],
    file_label: str,
    raw_lines: list[str],
    ignored_lines: set[int],
    config: ScanConfig,
    surface: str,
    check_units: bool,
) -> list[Finding]:
    findings: list[Finding] = []

    def scrub_allowed(text: str) -> str:
        if not config.allow:
            return text
        out = text
        for token in config.allow:
            if token:
                out = out.replace(token, " ")
        return out

    has_spaced_cjk = False
    unspaced_hits: list[tuple[int, str]] = []
    seen_punct_lines: set[int] = set()
    seen_unit_lines: set[int] = set()

    for lineno, text in segments:
        if lineno in ignored_lines or not text.strip():
            continue
        checked = scrub_allowed(text)

        if config.is_rule_enabled("cjk-punct-extra-space") and lineno not in seen_punct_lines:
            m_before = CJK_SPACE_BEFORE_PUNCT_RE.search(checked)
            m_after = CJK_SPACE_AFTER_PUNCT_RE.search(checked)
            if m_before or m_after:
                seen_punct_lines.add(lineno)
                punct = (m_before or m_after).group(1)  # type: ignore[union-attr]
                findings.append(
                    Finding(
                        file=file_label,
                        line=lineno,
                        severity="P1",
                        surface=surface,
                        rule_id="cjk-punct-extra-space",
                        message=f"Remove extra ASCII space adjacent to full-width CJK punctuation '{punct}'.",
                        snippet=raw_lines[lineno - 1].strip(),
                    )
                )

        if SPACED_CJK_LATIN_RE.search(checked):
            has_spaced_cjk = True
        m_unspaced = UNSPACED_CJK_LATIN_RE.search(checked)
        if m_unspaced:
            unspaced_hits.append((lineno, m_unspaced.group(0)))

        if check_units and config.is_rule_enabled("breakable-number-unit") and lineno not in seen_unit_lines:
            m_unit = BREAKABLE_UNIT_RE.search(checked)
            if m_unit:
                seen_unit_lines.add(lineno)
                pair = m_unit.group(0)
                findings.append(
                    Finding(
                        file=file_label,
                        line=lineno,
                        severity="P2",
                        surface=surface,
                        rule_id="breakable-number-unit",
                        # skill-wording: ignore-next-line
                        message=f"Bind number and unit '{pair}' with a non-breaking space (&nbsp;) so the unit never wraps alone.",
                        snippet=raw_lines[lineno - 1].strip(),
                    )
                )

    if unspaced_hits and (config.strict_cjk_spacing or has_spaced_cjk) and config.is_rule_enabled("inconsistent-cjk-latin-spacing"):
        reason = (
            "Add spacing (or enable CSS text-autospace: normal) between CJK and Latin/digits"
            if config.strict_cjk_spacing
            else "File mixes spaced and unspaced CJK-Latin boundaries"
        )
        seen_lines: set[int] = set()
        for lineno, sample in unspaced_hits:
            if lineno in seen_lines:
                continue
            seen_lines.add(lineno)
            findings.append(
                Finding(
                    file=file_label,
                    line=lineno,
                    severity="P1",
                    surface=surface,
                    rule_id="inconsistent-cjk-latin-spacing",
                    message=f"{reason} (found '{sample}').",
                    snippet=raw_lines[lineno - 1].strip(),
                )
            )

    return findings


def scan_template_file(
    source: str,
    file_label: str,
    ext: str,
    ignored_lines: set[int],
    config: ScanConfig,
) -> list[Finding]:
    findings: list[Finding] = []
    raw_lines = source.splitlines()
    default_surface = "ui" if config.surface == "auto" else config.surface

    # 1. Embedded <style> blocks
    for m_style in STYLE_TAG_RE.finditer(source):
        style_body = m_style.group(1)
        style_start_line = line_number_at(source, m_style.start(1)) - 1
        findings.extend(
            scan_css_text(
                style_body,
                file_label,
                raw_lines,
                ignored_lines,
                config,
                line_offset=style_start_line,
            )
        )

    clean = strip_template_comments_keep_lines(source)
    if ext == ".astro" and clean.startswith("---"):
        m_fm = re.match(r"^---\r?\n.*?\r?\n---(?:\r?\n|$)", clean, flags=re.DOTALL)
        if m_fm:
            clean = mask_preserving_newlines(m_fm.group(0)) + clean[m_fm.end() :]
    no_scripts = SCRIPT_OR_CODE_BLOCK_RE.sub(lambda m: mask_preserving_newlines(m.group(0)), clean)

    def emit(lineno: int, severity: str, surface: str, rule_id: str, message: str) -> None:
        if lineno in ignored_lines or not config.is_rule_enabled(rule_id):
            return
        snippet = raw_lines[lineno - 1].strip() if 1 <= lineno <= len(raw_lines) else ""
        if config.allow and any(tok in snippet for tok in config.allow):
            return
        findings.append(
            Finding(
                file=file_label,
                line=lineno,
                severity=severity,
                surface=surface,
                rule_id=rule_id,
                message=message,
                snippet=snippet,
            )
        )

    heading_tag_ranges: list[tuple[int, int]] = []
    for m_open_h in re.finditer(r"<h[1-6]\b[^>]*>", clean, flags=re.IGNORECASE):
        heading_tag_ranges.append((m_open_h.start(), m_open_h.end()))

    # 2. Tailwind utility checks on class / className attributes
    for m_cls in CLASS_ATTR_RE.finditer(clean):
        cls_val = next((g for g in m_cls.groups() if g is not None), "")
        if not cls_val.strip():
            continue
        cls_val_clean = re.sub(r"\$\{[^}]*\}", " ", cls_val)
        tokens = cls_val_clean.split()
        pos = m_cls.start()
        lineno = line_number_at(clean, pos)
        in_heading_tag = any(s <= pos < e for s, e in heading_tag_ranges)
        hit_rules = analyze_tailwind_classes(tokens, is_heading_tag=in_heading_tag)

        if "clipped-descender-risk" in hit_rules:
            emit(
                lineno,
                "P0",
                default_surface,
                "clipped-descender-risk",
                "Tight Tailwind leading (leading-none / <= 1.15) with overflow-hidden/truncate clips g, y, p descenders.",
            )
        if "justify-without-hyphens" in hit_rules:
            emit(
                lineno,
                "P1",
                "prose" if config.surface == "auto" else config.surface,
                "justify-without-hyphens",
                "Tailwind text-justify without hyphens-auto creates wide word-gap rivers in narrow columns.",
            )
        if "all-caps-no-tracking" in hit_rules:
            emit(
                lineno,
                "P2",
                "display" if config.surface == "auto" else config.surface,
                "all-caps-no-tracking",
                "Tailwind uppercase lacks positive tracking (add tracking-wide or tracking-[0.08em]).",
            )
        if "display-heading-loose-leading" in hit_rules:
            emit(
                lineno,
                "P2",
                "display" if config.surface == "auto" else config.surface,
                "display-heading-loose-leading",
                "Large Tailwind display text (text-4xl+) uses loose leading. Use leading-tight or leading-[1.1].",
            )
        if "symmetric-heading-margin" in hit_rules:
            emit(
                lineno,
                "P2",
                "display" if config.surface == "auto" else config.surface,
                "symmetric-heading-margin",
                "Heading uses equal top and bottom Tailwind margin (my-*). Use wider mt-* and tighter mb-* for proximity.",
            )

    # 3. Hardcoded <br> inside <p> prose blocks
    for m_p in PARAGRAPH_BLOCK_RE.finditer(no_scripts):
        p_inner = m_p.group(1)
        for m_br in BR_TAG_RE.finditer(p_inner):
            br_line = line_number_at(no_scripts, m_p.start(1) + m_br.start())
            emit(
                br_line,
                "P2",
                "prose" if config.surface == "auto" else config.surface,
                "br-in-prose-paragraph",
                # skill-wording: ignore-next-line
                "Hardcoded <br> inside <p> breaks unevenly on responsive viewports. Use measure, separate <p>, or &nbsp;.",
            )

    # 4. Centered heading ending in full-width CJK punctuation without optical offset
    for m_h in HEADING_BLOCK_RE.finditer(no_scripts):
        attrs = m_h.group(2)
        inner_html = m_h.group(3)
        is_centered = bool(re.search(r"\btext-center\b|text-align\s*:\s*center", attrs, re.IGNORECASE))
        has_offset = bool(OPTICAL_OFFSET_RE.search(attrs) or OPTICAL_OFFSET_RE.search(inner_html))
        visible = strip_tags_to_text(inner_html)
        if is_centered and not has_offset and CJK_TRAIL_PUNCT_RE.search(visible):
            h_line = line_number_at(no_scripts, m_h.start())
            emit(
                h_line,
                "P2",
                "display" if config.surface == "auto" else config.surface,
                "centered-cjk-trailing-punct",
                "Centered heading ends with full-width punctuation, shifting optical center left by ~0.25em (offset trailing glyph by -0.5em).",
            )

    # 5. Visible copy segments (JSX/HTML element children + user-facing attributes)
    copy_segments = extract_jsx_or_html_visible_text(no_scripts, is_jsx_like=(ext in JSX_LIKE_EXTS))

    for m_attr in VISIBLE_ATTR_RE.finditer(no_scripts):
        val = m_attr.group(1) if m_attr.group(1) is not None else (m_attr.group(2) or "")
        val_clean = HTML_ENTITY_NBSP_RE.sub("\u00a0", val).strip()
        if val_clean:
            copy_segments.append((line_number_at(no_scripts, m_attr.start()), val_clean))

    findings.extend(
        scan_copy_lines(
            copy_segments,
            file_label,
            raw_lines,
            ignored_lines,
            config,
            default_surface,
            check_units=True,
        )
    )
    return findings


def split_markdown_table_cells(line: str) -> list[str]:
    """Split a Markdown pipe-table row into trimmed cell texts without splitting inside code spans or \\|."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(stripped)
    while i < n:
        if stripped[i] == "\\" and i + 1 < n:
            buf.append(stripped[i + 1] if stripped[i + 1] == "|" else stripped[i : i + 2])
            i += 2
            continue
        if stripped[i] == "`":
            run = 1
            while i + run < n and stripped[i + run] == "`":
                run += 1
            close = stripped.find("`" * run, i + run)
            if close != -1:
                buf.append(stripped[i : close + run])
                i = close + run
                continue
            buf.append("`" * run)
            i += run
            continue
        if stripped[i] == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(stripped[i])
        i += 1
    cells.append("".join(buf).strip())
    return cells


def scrub_markdown_inline(text: str) -> str:
    scrubbed = re.sub(r"`+[^`]*`+", " ", text)
    scrubbed = MD_LINK_RE.sub(r"\1", scrubbed)
    scrubbed = HTML_ENTITY_NBSP_RE.sub("\u00a0", scrubbed)
    scrubbed = re.sub(r"https?://\S+", " ", scrubbed)
    return scrubbed.strip()


def scan_markdown_file(
    source: str,
    file_label: str,
    ignored_lines: set[int],
    config: ScanConfig,
) -> list[Finding]:
    raw_lines = source.splitlines()
    surface = "prose" if config.surface == "auto" else config.surface
    start_idx = 0
    if raw_lines and raw_lines[0].strip() == "---":
        for idx in range(1, len(raw_lines)):
            if raw_lines[idx].strip() == "---":
                start_idx = idx + 1
                break

    in_fence = False
    fence_char = ""
    fence_len = 0
    in_comment = False
    segments: list[tuple[int, str]] = []

    for idx in range(start_idx, len(raw_lines)):
        lineno = idx + 1
        line = raw_lines[idx]

        if in_comment:
            end_c = line.find("-->")
            if end_c == -1:
                continue
            in_comment = False
            line = line[end_c + 3 :]

        while "<!--" in line:
            s_c = line.find("<!--")
            e_c = line.find("-->", s_c + 4)
            if e_c == -1:
                line = line[:s_c]
                in_comment = True
                break
            line = line[:s_c] + " " + line[e_c + 3 :]

        if not in_fence:
            m_open = FENCE_OPEN_RE.match(line)
            if m_open and not (m_open.group(1)[0] == "`" and "`" in m_open.group(2)):
                in_fence = True
                fence_char = m_open.group(1)[0]
                fence_len = len(m_open.group(1))
                continue
        else:
            m_close = FENCE_CLOSE_RE.match(line)
            if m_close and m_close.group(1)[0] == fence_char and len(m_close.group(1)) >= fence_len:
                in_fence = False
            continue

        if TABLE_SEP_RE.match(line):
            continue

        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            for cell in split_markdown_table_cells(stripped):
                scrubbed_cell = scrub_markdown_inline(cell)
                if scrubbed_cell:
                    segments.append((lineno, scrubbed_cell))
            continue

        scrubbed = scrub_markdown_inline(line)
        if scrubbed:
            segments.append((lineno, scrubbed))

    return scan_copy_lines(
        segments,
        file_label,
        raw_lines,
        ignored_lines,
        config,
        surface,
        check_units=config.check_markdown_units,
    )


def matches_exclude(rel_posix: str, patterns: list[str] | None) -> bool:
    if not patterns:
        return False
    for pat in patterns:
        norm = pat.strip()
        if not norm:
            continue
        if fnmatch.fnmatch(rel_posix, norm) or fnmatch.fnmatch(Path(rel_posix).name, norm):
            return True
        if norm.endswith("/**") and rel_posix.startswith(norm[:-2]):
            return True
    return False


def iter_target_files(targets: list[str], exclude_paths: list[str] | None) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    cwd = Path.cwd()

    for raw in targets:
        target = Path(raw)
        if not target.exists():
            raise FileNotFoundError(f"path not found: {raw}")
        if target.is_file():
            resolved = target.resolve()
            if resolved not in seen and target.suffix.lower() in SUPPORTED_EXTS:
                seen.add(resolved)
                files.append(target)
            continue

        for root, dirs, filenames in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in DEFAULT_EXCLUDED_DIRS)
            root_path = Path(root)
            for fname in sorted(filenames):
                if fname.endswith(".min.css"):
                    continue
                fpath = root_path / fname
                if fpath.suffix.lower() not in SUPPORTED_EXTS:
                    continue
                try:
                    rel_posix = fpath.resolve().relative_to(cwd.resolve()).as_posix()
                except ValueError:
                    rel_posix = fpath.as_posix()
                if matches_exclude(rel_posix, exclude_paths):
                    continue
                resolved = fpath.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    files.append(fpath)

    return files


def scan_files(targets: list[str], config: ScanConfig | None = None) -> list[Finding]:
    cfg = config or ScanConfig()
    files = iter_target_files(targets, cfg.exclude_paths)
    all_findings: list[Finding] = []
    cwd = Path.cwd().resolve()

    for fpath in files:
        try:
            source = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        try:
            label = fpath.resolve().relative_to(cwd).as_posix()
        except ValueError:
            label = fpath.as_posix()

        ext = fpath.suffix.lower()
        ignored = collect_ignored_lines(source, is_markdown=(ext in MARKDOWN_EXTS))
        if ext in STYLE_EXTS:
            file_findings = scan_css_text(source, label, source.splitlines(), ignored, cfg)
        elif ext in TEMPLATE_EXTS:
            file_findings = scan_template_file(source, label, ext, ignored, cfg)
        elif ext in MARKDOWN_EXTS:
            file_findings = scan_markdown_file(source, label, ignored, cfg)
        else:
            file_findings = []

        all_findings.extend(sorted(file_findings, key=lambda f: (f.line, f.rule_id)))

    return all_findings


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Scan CSS, HTML/JSX templates, and mixed CJK-Latin copy for mechanical typography defects."
    )
    parser.add_argument("targets", nargs="+", help="Files or directories to scan.")
    parser.add_argument(
        "--surface",
        choices=ALL_SURFACES,
        default="auto",
        help="Force a typographic surface instead of automatic inference.",
    )
    parser.add_argument(
        "--strict-cjk-spacing",
        action="store_true",
        help="Flag every unspaced CJK-Latin/digit boundary instead of intra-file inconsistency only.",
    )
    parser.add_argument(
        "--check-markdown-units",
        action="store_true",
        help="Check breakable number-unit spaces inside Markdown prose.",
    )
    parser.add_argument("--config", help="Path to a typography.json configuration file.")
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output human-readable lines or JSON.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    cfg = ScanConfig(
        surface=args.surface,
        strict_cjk_spacing=args.strict_cjk_spacing,
        check_markdown_units=args.check_markdown_units,
    )

    if args.config:
        cfg_path = Path(args.config)
        if not cfg_path.is_file():
            print(f"ERROR: config file not found: {args.config}", file=sys.stderr)
            return 2
        try:
            raw_cfg = load_config(cfg_path)
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR: invalid config {args.config}: {exc}", file=sys.stderr)
            return 2
        cfg.disable_rules = set(raw_cfg.get("disableRules", []))
        cfg.exclude_paths = list(raw_cfg.get("excludePaths", []))
        cfg.allow = list(raw_cfg.get("allow", []))
        if "strictCjkSpacing" in raw_cfg and not args.strict_cjk_spacing:
            cfg.strict_cjk_spacing = bool(raw_cfg["strictCjkSpacing"])
        if "checkMarkdownUnits" in raw_cfg and not args.check_markdown_units:
            cfg.check_markdown_units = bool(raw_cfg["checkMarkdownUnits"])

    try:
        findings = scan_files(args.targets, cfg)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        payload = {
            "count": len(findings),
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if not findings:
            print("OK: 0 typography findings.")
        else:
            for f in findings:
                print(f"{f.file}:{f.line}: [{f.severity}] [{f.surface}] {f.rule_id}: {f.message}")
                if f.snippet:
                    print(f"  > {f.snippet}")
            print(f"\nFound {len(findings)} typography issue(s).")

    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
