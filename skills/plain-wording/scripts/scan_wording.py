#!/usr/bin/env python3
"""Zero-dependency wording scanner for UI copy, developer docs, and public doc comments.

Uses a dialect-driven single-pass lexer for code files, AST/tokenize extraction
for Python, and a CommonMark-aware single-pass parser for Markdown/MDX/RST docs.
Checks each text surface against audience-aware STE-inspired plain-language
rules, project terminology, word limits, and relative Markdown links.

Usage:
  python3 scan_wording.py <file_or_dir> [...]
  python3 scan_wording.py --surface doc-comments src/
  python3 scan_wording.py --config plain-wording.json --include-doc-comments src/copy/ docs/
  python3 scan_wording.py --surface docs --max-words 30 --format json docs/
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import sys
import tokenize
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

ALL_SURFACES = ("ui", "docs", "doc-comments")
ALLOWED_SURFACE_SET = set(ALL_SURFACES)

JS_TS_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
JSX_EXTS = {".tsx", ".jsx"}
C_LIKE_EXTS = JS_TS_EXTS | {".swift", ".go", ".rs", ".java", ".kt"}
CODE_EXTS = C_LIKE_EXTS | {".py"}
LOCALE_EXTS = {".json"}
MARKDOWN_EXTS = {".md", ".mdx"}
DOC_EXTS = MARKDOWN_EXTS | {".rst", ".txt"}
SUPPORTED_EXTS = CODE_EXTS | LOCALE_EXTS | DOC_EXTS

DEFAULT_EXCLUDED_DIRS = {
    "node_modules",
    ".git",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
}

ALLOWED_CONFIG_KEYS = {
    "terminology",
    "extraRules",
    "disableRules",
    "allow",
    "excludeBlocks",
    "excludeSections",
    "excludePaths",
    "maxWords",
    "uiMaxWords",
    "docsMaxWords",
}

REGEX_PREV_KEYWORDS = {
    "return", "case", "throw", "in", "of", "typeof", "void",
    "delete", "new", "await", "yield", "else", "do",
}
REGEX_PREV_PUNCTS = {
    "=", "(", "[", "{", ",", ":", ";", "!", "?", "&", "|",
    "^", "~", "+", "-", "*", "%", "<", ">", "=>",
}


@dataclass(frozen=True)
class LanguageDialect:
    is_js_ts: bool = False
    is_jsx: bool = False
    has_templates: bool = False
    has_go_raw_strings: bool = False
    has_rust_raw_strings: bool = False
    has_triple_quotes: bool = False
    triple_quotes_raw: bool = False
    char_only_single_quotes: bool = False
    nested_block_comments: bool = False
    slash_doc_comments: bool = False


def get_dialect(ext: str) -> LanguageDialect:
    if ext in JS_TS_EXTS:
        return LanguageDialect(is_js_ts=True, is_jsx=(ext in JSX_EXTS), has_templates=True)
    if ext == ".rs":
        return LanguageDialect(
            has_rust_raw_strings=True,
            char_only_single_quotes=True,
            nested_block_comments=True,
            slash_doc_comments=True,
        )
    if ext == ".go":
        return LanguageDialect(has_go_raw_strings=True, char_only_single_quotes=True)
    if ext == ".swift":
        return LanguageDialect(
            has_triple_quotes=True,
            nested_block_comments=True,
            slash_doc_comments=True,
        )
    if ext == ".kt":
        return LanguageDialect(
            has_triple_quotes=True,
            triple_quotes_raw=True,
            char_only_single_quotes=True,
            nested_block_comments=True,
        )
    if ext == ".java":
        return LanguageDialect(has_triple_quotes=True, char_only_single_quotes=True)
    return LanguageDialect()


# skill-wording: ignore-start
# plain-wording: ignore-start
DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "id": "modal-may",
        "name": "ambiguous modal 'may' (use 'can' for ability/permission, 'possibly' for chance)",
        "pattern": r"(?<!\d\s)\bmay\b(?!\s+\d{1,4}\b)",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "future-conditional",
        "name": "future/conditional tense (prefer present tense over 'would'/'will')",
        "pattern": r"\b(would|will)\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "coined-phrase",
        "name": "coined or unnatural phrase",
        "pattern": r"\b(needs your ok|kept closed|files of passwords|passwords and keys open)\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "garden-path",
        "name": "garden-path phrasing",
        "pattern": r"\b(read before apply|each time keeps)\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "non-native",
        "name": "non-native collocation or literal translation",
        "pattern": r"\b(settings from before|to any place|needs more than \d+|from nothing|shortened form)\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "non-native",
        "name": "non-native collocation in UI copy (prefer 'is writable')",
        "pattern": r"\bcan be written\b",
        "flags": "i",
        "surfaces": ["ui"],
    },
    {
        "id": "phrasal-verb",
        "name": "phrasal verb (prefer a single plain verb)",
        "pattern": r"\b(write over|written over|take out|go back to|come back|sends data out|let in|keep out|go through|came in)\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "jargon",
        "name": "developer jargon in end-user UI copy",
        "pattern": r"\b(consent|configured|provider|hostname|exempt)\b",
        "flags": "i",
        "surfaces": ["ui"],
    },
    {
        "id": "vague-directive",
        "name": "vague directive (replace filler with a concrete rule, command, or default)",
        "pattern": (
            r"\b(handles?\s+[a-z]+\s+appropriately|follow\s+best\s+practices|"
            r"as\s+appropriate|where\s+appropriate|properly\s+handles?)\b|"
            r"(?:适当处理|妥善处理|按最佳实践处理|视情况处理)"
        ),
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "minimizing-filler",
        "name": "minimizing or throat-clearing filler (state the direct instruction or condition)",
        "pattern": (
            r"\b(simply\s+(?:run|call|add|set|pass|use|install|configure|open|parse[sd]?)|"
            r"just\s+(?:run|call|add|set|pass|use|install|configure|open)|"
            r"obviously|trivially|please\s+note\s+that|it\s+should\s+be\s+noted\s+that)\b|"
            r"(?:只需简单|需要注意的是)"
        ),
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "semicolon-chain",
        "name": "semicolon joining statements (split into separate sentences)",
        "pattern": r"[;；](?=\s*\S)",
        "flags": "",
        "prose_only": True,
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "double-punctuation",
        "name": "double punctuation",
        "pattern": r"(?<!\.)\.\.(?![./])|(?<!\.\.)\.\)\.|!\.|\?\.|。）。|。。",
        "flags": "",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
    {
        "id": "repeated-word",
        "name": "repeated consecutive word",
        "pattern": r"\b([A-Za-z]{2,})\s+\1\b",
        "flags": "i",
        "surfaces": ["ui", "docs", "doc-comments"],
    },
]
# plain-wording: ignore-end
# skill-wording: ignore-end

DIRECTIVE_RE = re.compile(
    r"(?:plain-wording|plain-ui-copy):\s*(ignore-next-line|ignore-start|ignore-end|surface=(?:ui|docs|doc-comments|reset))\b"
)
IMPORT_LINE_RE = re.compile(
    r"^\s*(?:"
    r"import\s+(?:type\s+)?(?:[^{;\n]*\{[^}]*\}\s*from|[^;\n]*\bfrom)\s+['\"][^'\"]+['\"]"
    r"|import\s+(?:[A-Za-z_.]\w*\s+)?['\"][^'\"]+['\"]"
    r"|export\s+(?:type\s+)?(?:\*(?:\s+as\s+\w+)?|\{[^}]*\})\s+from\s+['\"][^'\"]+['\"]"
    r")\s*;?\s*(?://[^\n]*)?$",
    re.MULTILINE,
)
FENCE_OPEN_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})\s*$")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
TABLE_SEP_RE = re.compile(
    r"^\s*\|?(?:\s*:?-{1,}:?\s*\|)+\s*(?::?-{1,}:?\s*\|?)?\s*$|^\s*\|\s*:?-{1,}:?\s*\|\s*$"
)
HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
REF_LINK_DEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*\S+")
LIST_PREFIX_RE = re.compile(r"^\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
BLOCKQUOTE_PREFIX_RE = re.compile(r"^\s*(?:>\s*)+")
AUTOLINK_RE = re.compile(r"<(?:[A-Za-z][A-Za-z0-9+.-]*://[^\s<>]+|mailto:[^\s<>]+)>")
HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9_-]*(?:\s+[^<>]*)?/?>")
HTML_ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]{1,12}|#\d{1,6}|#x[0-9A-Fa-f]{1,6});")
JAVADOC_INLINE_CODE_RE = re.compile(r"\{@(?:code|literal)\s+[^}]*\}")
JSDOC_IDENT_TAG_RE = re.compile(
    r"^\s*@(?:param|arg|argument|prop|property|template|typeparam)\b(?:\s+\{[^}]*\})?(?:\s+\[?[A-Za-z0-9_.$=-]+\]?)?\s*(?:-\s*)?"
)
JSDOC_PROSE_TAG_RE = re.compile(r"^\s*@[A-Za-z0-9_-]+(?:\s+\{[^}]*\})?\s*(?:-\s*)?")
RST_CODE_DIRECTIVE_RE = re.compile(
    r"^(\s*)\.\.\s+(?:code-block|sourcecode|code|literalinclude|raw|math|parsed-literal)::(.*)$"
)
MDX_DECL_EXPORT_RE = re.compile(r"^\s*export\s+(?:default\b|const\b|let\b|var\b|function\b|async\s+function\b|class\b)")
YAML_KEY_LINE_RE = re.compile(r"^[A-Za-z0-9_-]+\s*:")
CHAR_LITERAL_RE = re.compile(r"^'(?:[^'\\\n]|\\(?:x[0-9A-Fa-f]{2}|u\{[0-9A-Fa-f_]+\}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.))'")
GO_DIRECTIVE_RE = re.compile(r"^\s*//(?:go:|line\s|\+build\b|\s*\+build\b)")
GO_EXPORTED_TOP_RE = re.compile(
    r"^\s*(?:package\s+[A-Za-z_]\w*|(?:type|var|const)\s+[A-Z]\w*|func\s+(?:\([^)]*\)\s*)?[A-Z]\w*)\b"
)
GO_EXPORTED_MEMBER_RE = re.compile(r"^[ \t]+[A-Z]\w*\b")
URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
FSTRING_ESCAPE_RE = re.compile(r"\\([nrt\\'\"]|x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8})")


@dataclass(frozen=True)
class LexToken:
    kind: str
    line: int
    end_line: int
    text: str
    raw: str = ""


@dataclass(frozen=True)
class LinkRef:
    line: int
    raw_target: str
    raw_line: str


@dataclass(frozen=True)
class Segment:
    location: str
    line: int
    surface: str
    text: str
    raw_text: str | None = None


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    location: str
    surface: str
    rule_id: str
    rule_name: str
    text: str


# ---------------------------------------------------------------------------
# Path and config helpers
# ---------------------------------------------------------------------------


def compile_flags(flag_str: str) -> int:
    flags = 0
    if "i" in flag_str:
        flags |= re.IGNORECASE
    if "m" in flag_str:
        flags |= re.MULTILINE
    if "s" in flag_str:
        flags |= re.DOTALL
    return flags


def normalize_path_str(raw: str) -> str:
    text = raw.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def normalize_rel_path(path: Path) -> str:
    return normalize_path_str(path.as_posix())


def is_path_excluded(rel_path: str, exclude_paths: list[str]) -> bool:
    norm = normalize_path_str(rel_path)
    for raw in exclude_paths:
        pat = normalize_path_str(str(raw).strip()).rstrip("/")
        if not pat:
            continue
        if (
            norm == pat
            or norm.startswith(pat + "/")
            or norm.endswith("/" + pat)
            or ("/" + pat + "/") in ("/" + norm)
        ):
            return True
    return False


def strip_excluded_blocks(source: str, rel_path: str, exclude_blocks: list[dict[str, Any]]) -> str:
    """Replace excluded ranges with matching newlines so line numbers stay accurate."""
    norm_rel = normalize_path_str(rel_path)
    for block in exclude_blocks:
        target = normalize_path_str(str(block.get("file") or ""))
        if target and not (norm_rel == target or norm_rel.endswith("/" + target)):
            continue
        start_marker = block.get("start")
        end_marker = block.get("end")
        if not start_marker:
            continue
        search_from = 0
        while True:
            start_idx = source.find(start_marker, search_from)
            if start_idx == -1:
                break
            if end_marker:
                end_idx = source.find(end_marker, start_idx + len(start_marker))
                if end_idx == -1:
                    end_idx = len(source)
                else:
                    end_idx += len(end_marker)
            else:
                end_idx = len(source)
            removed = source[start_idx:end_idx]
            replacement = "\n" * removed.count("\n")
            source = source[:start_idx] + replacement + source[end_idx:]
            search_from = start_idx + len(replacement)
            if not end_marker:
                break
    return source


def strip_imports_preserve_lines(source: str, ext: str = "") -> str:
    def _blank(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    _ = ext
    return IMPORT_LINE_RE.sub(_blank, source)


def apply_directives(
    text: str,
    comment_end_line: int,
    ignored: bool,
    ignore_next_line: int,
    surface_override: str | None,
) -> tuple[bool, int, str | None]:
    for match in DIRECTIVE_RE.finditer(text):
        token = match.group(1)
        if token == "ignore-start":
            ignored = True
        elif token == "ignore-end":
            ignored = False
        elif token == "ignore-next-line":
            ignore_next_line = comment_end_line + 1
        elif token == "surface=reset":
            surface_override = None
        elif token.startswith("surface="):
            surface_override = token.split("=", 1)[1]
    return ignored, ignore_next_line, surface_override


def _validate_str_list(data: dict[str, Any], key: str) -> None:
    if key not in data:
        return
    val = data[key]
    if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
        raise ValueError(f"Config key '{key}' must be a list of strings.")


def _validate_optional_positive_int(data: dict[str, Any], key: str) -> None:
    if key not in data or data[key] is None:
        return
    val = data[key]
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise ValueError(f"Config key '{key}' must be a positive integer.")


def _validate_surfaces(raw: Any, context: str) -> list[str]:
    if raw is None:
        return list(ALL_SURFACES)
    if not isinstance(raw, list) or not raw or not all(isinstance(s, str) for s in raw):
        raise ValueError(f"{context}: 'surfaces' must be a non-empty list of strings.")
    unknown = sorted(set(raw) - ALLOWED_SURFACE_SET)
    if unknown:
        raise ValueError(f"{context}: unknown surface(s): {', '.join(unknown)}.")
    return list(raw)


def validate_config(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Config file must contain a JSON object.")
    unknown = sorted(set(data.keys()) - ALLOWED_CONFIG_KEYS)
    if unknown:
        raise ValueError(f"Unknown config key(s): {', '.join(unknown)}.")

    for key in ("disableRules", "allow", "excludeSections", "excludePaths"):
        _validate_str_list(data, key)
    for key in ("maxWords", "uiMaxWords", "docsMaxWords"):
        _validate_optional_positive_int(data, key)

    if "extraRules" in data:
        extra = data["extraRules"]
        if not isinstance(extra, list):
            raise ValueError("Config key 'extraRules' must be a list of rule objects.")
        for idx, rule in enumerate(extra):
            ctx = f"extraRules[{idx}]"
            if not isinstance(rule, dict):
                raise ValueError(f"{ctx} must be an object.")
            for req in ("id", "name", "pattern"):
                if not isinstance(rule.get(req), str) or not rule[req]:
                    raise ValueError(f"{ctx} requires a non-empty string '{req}'.")
            flags = rule.get("flags", "")
            if not isinstance(flags, str):
                raise ValueError(f"{ctx}: 'flags' must be a string.")
            _validate_surfaces(rule.get("surfaces"), ctx)
            try:
                re.compile(rule["pattern"], compile_flags(flags))
            except re.error as exc:
                raise ValueError(f"{ctx}: invalid regex pattern: {exc}") from exc

    if "terminology" in data:
        entries = data["terminology"]
        if not isinstance(entries, list):
            raise ValueError("Config key 'terminology' must be a list of objects.")
        for idx, entry in enumerate(entries):
            ctx = f"terminology[{idx}]"
            if not isinstance(entry, dict):
                raise ValueError(f"{ctx} must be an object.")
            if not isinstance(entry.get("prefer"), str) or not entry["prefer"].strip():
                raise ValueError(f"{ctx} requires a non-empty string 'prefer'.")
            avoid = entry.get("avoid")
            if not isinstance(avoid, list) or not all(isinstance(t, str) for t in avoid):
                raise ValueError(f"{ctx} requires 'avoid' to be a list of strings.")
            if "caseSensitive" in entry and not isinstance(entry["caseSensitive"], bool):
                raise ValueError(f"{ctx}: 'caseSensitive' must be a boolean.")
            _validate_surfaces(entry.get("surfaces"), ctx)

    if "excludeBlocks" in data:
        blocks = data["excludeBlocks"]
        if not isinstance(blocks, list):
            raise ValueError("Config key 'excludeBlocks' must be a list of objects.")
        for idx, block in enumerate(blocks):
            ctx = f"excludeBlocks[{idx}]"
            if not isinstance(block, dict):
                raise ValueError(f"{ctx} must be an object.")
            if not isinstance(block.get("start"), str) or not block["start"]:
                raise ValueError(f"{ctx} requires a non-empty string 'start'.")
            if "file" in block and block["file"] is not None and not isinstance(block["file"], str):
                raise ValueError(f"{ctx}: 'file' must be a string.")
            if "end" in block and block["end"] is not None and not isinstance(block["end"], str):
                raise ValueError(f"{ctx}: 'end' must be a string or null.")

    return data


def load_config(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    try:
        raw_text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Could not read config file '{path}': {exc.strerror or exc}.") from exc
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in config file '{path}' (line {exc.lineno}): {exc.msg}.") from exc
    return validate_config(data)


# ---------------------------------------------------------------------------
# Unified dialect-driven C-like lexer
# ---------------------------------------------------------------------------


def lex_c_like(source: str, ext: str) -> list[LexToken]:
    """Single-pass dialect-driven lexer for JS/TS, JSX/TSX, Rust, Go, Swift, Java, and Kotlin."""
    dialect = get_dialect(ext)
    tokens: list[LexToken] = []
    n = len(source)
    i = 0
    line = 1

    last_sig_kind = "start"
    last_sig_text = ""

    def advance(count: int = 1) -> None:
        nonlocal i, line
        for _ in range(count):
            if i < n:
                if source[i] == "\n":
                    line += 1
                i += 1

    def record_sig(kind: str, text: str) -> None:
        nonlocal last_sig_kind, last_sig_text
        last_sig_kind = kind
        last_sig_text = text

    def emit_code_punct(text: str) -> str:
        tokens.append(LexToken("code_punct", line, line, text, text))
        record_sig("code_punct", text)
        return text

    def regex_allowed() -> bool:
        if last_sig_kind == "start":
            return True
        if last_sig_kind == "code_punct" and last_sig_text in REGEX_PREV_PUNCTS:
            return True
        if last_sig_kind == "code_ident" and last_sig_text in REGEX_PREV_KEYWORDS:
            return True
        return False

    def decode_escape(nxt: str) -> str:
        if nxt == "n":
            return "\n"
        if nxt == "t":
            return "\t"
        if nxt == "r":
            return "\r"
        return nxt

    def read_line_comment() -> None:
        start = i
        start_line = line
        while i < n and source[i] != "\n":
            advance()
        raw = source[start:i]
        if dialect.slash_doc_comments and (
            (raw.startswith("///") and not raw.startswith("////")) or raw.startswith("//!")
        ):
            tokens.append(LexToken("slash_doc", start_line, line, raw[3:].lstrip(), raw))
        else:
            tokens.append(LexToken("line_comment", start_line, line, raw[2:], raw))

    def read_block_comment() -> None:
        start = i
        start_line = line
        is_doc = i + 2 < n and source[i + 2] == "*" and not (i + 3 < n and source[i + 3] in ("*", "/"))
        advance(2)
        depth = 1
        end_body = i
        while i < n and depth > 0:
            if dialect.nested_block_comments and source[i] == "/" and i + 1 < n and source[i + 1] == "*":
                depth += 1
                advance(2)
            elif source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                depth -= 1
                if depth == 0:
                    end_body = i
                advance(2)
            else:
                advance()
        if depth > 0:
            end_body = i
        raw = source[start:i]
        if is_doc:
            body = source[start + 3 : end_body]
            tokens.append(LexToken("doc_block", start_line, line, body, raw))
        else:
            tokens.append(LexToken("block_comment", start_line, line, raw, raw))

    def read_quoted_string(quote: str) -> None:
        start_line = line
        out: list[str] = []
        advance()
        while i < n and source[i] != quote:
            if source[i] == "\\" and i + 1 < n:
                out.append(decode_escape(source[i + 1]))
                advance(2)
            else:
                out.append(source[i])
                advance()
        if i < n and source[i] == quote:
            advance()
        tokens.append(LexToken("string", start_line, line, "".join(out)))
        record_sig("string", quote)

    def read_triple_quoted() -> None:
        start_line = line
        out: list[str] = []
        advance(3)
        while i < n:
            if source.startswith('"""', i):
                if dialect.triple_quotes_raw:
                    q_end = i + 3
                    while q_end < n and source[q_end] == '"':
                        q_end += 1
                    extra = q_end - (i + 3)
                    if extra > 0:
                        out.append('"' * extra)
                        advance(extra)
                advance(3)
                break
            if not dialect.triple_quotes_raw and source[i] == "\\" and i + 1 < n:
                out.append(decode_escape(source[i + 1]))
                advance(2)
            else:
                out.append(source[i])
                advance()
        tokens.append(LexToken("string", start_line, line, "".join(out)))
        record_sig("string", '"""')

    def read_go_raw_string() -> None:
        start_line = line
        advance()
        start = i
        while i < n and source[i] != "`":
            advance()
        text = source[start:i]
        if i < n and source[i] == "`":
            advance()
        tokens.append(LexToken("string", start_line, line, text))
        record_sig("string", "`")

    def try_read_rust_raw_string() -> bool:
        pos = i
        if pos < n and source[pos] in ("b", "c"):
            pos += 1
        if pos >= n or source[pos] != "r":
            return False
        pos += 1
        hashes = 0
        while pos < n and source[pos] == "#":
            hashes += 1
            pos += 1
        if pos >= n or source[pos] != '"':
            return False
        start_line = line
        advance(pos - i + 1)
        body_start = i
        closing = '"' + ("#" * hashes)
        while i < n and not source.startswith(closing, i):
            advance()
        text = source[body_start:i]
        if source.startswith(closing, i):
            advance(len(closing))
        tokens.append(LexToken("string", start_line, line, text))
        record_sig("string", '"')
        return True

    def read_js_regex() -> None:
        advance()
        in_class = False
        while i < n and source[i] != "\n":
            ch = source[i]
            if ch == "\\" and i + 1 < n:
                advance(2)
            elif ch == "[":
                in_class = True
                advance()
            elif ch == "]":
                in_class = False
                advance()
            elif ch == "/" and not in_class:
                advance()
                while i < n and source[i].isalpha():
                    advance()
                break
            else:
                advance()
        record_sig("regex", "/")

    def read_js_template() -> None:
        chunk: list[str] = []
        chunk_line = line
        advance()
        while i < n and source[i] != "`":
            if source[i] == "\\" and i + 1 < n:
                chunk.append(decode_escape(source[i + 1]))
                advance(2)
            elif source[i] == "$" and i + 1 < n and source[i + 1] == "{":
                text = "".join(chunk)
                if text:
                    tokens.append(LexToken("string", chunk_line, line, text))
                chunk = []
                advance(2)
                emit_code_punct("{")
                lex_until_brace_close()
                chunk_line = line
            else:
                if not chunk:
                    chunk_line = line
                chunk.append(source[i])
                advance()
        text = "".join(chunk)
        if text:
            tokens.append(LexToken("string", chunk_line, line, text))
        if i < n and source[i] == "`":
            advance()
        record_sig("string", "`")

    def step_one() -> str | None:
        ch = source[i]
        if ch.isspace():
            advance()
            return None
        if ch == "/" and i + 1 < n and source[i + 1] == "/":
            read_line_comment()
            return None
        if ch == "/" and i + 1 < n and source[i + 1] == "*":
            read_block_comment()
            return None
        if dialect.is_jsx and ch == "<" and i + 1 < n and source[i + 1] == "/":
            advance(2)
            return emit_code_punct("</")
        if dialect.is_js_ts and ch == "/" and regex_allowed():
            read_js_regex()
            return None
        if dialect.has_rust_raw_strings and ch in ("r", "b", "c") and try_read_rust_raw_string():
            return None
        if dialect.has_triple_quotes and source.startswith('"""', i):
            read_triple_quoted()
            return None
        if ch == '"':
            read_quoted_string('"')
            return None
        if ch == "'":
            if dialect.char_only_single_quotes:
                m = CHAR_LITERAL_RE.match(source[i : i + 16])
                if m:
                    advance(len(m.group(0)))
                    record_sig("char", "'")
                else:
                    advance()
                    emit_code_punct("'")
            else:
                read_quoted_string("'")
            return None
        if ch == "`":
            if dialect.has_templates:
                read_js_template()
            elif dialect.has_go_raw_strings:
                read_go_raw_string()
            else:
                advance()
                emit_code_punct("`")
            return None
        if ch.isalpha() or ch in ("_", "$"):
            start = i
            start_line = line
            advance()
            while i < n and (source[i].isalnum() or source[i] in ("_", "$")):
                advance()
            ident = source[start:i]
            tokens.append(LexToken("code_ident", start_line, line, ident, ident))
            record_sig("code_ident", ident)
            return ident
        if ch == "=" and i + 1 < n and source[i + 1] == ">":
            advance(2)
            return emit_code_punct("=>")
        if ch == "+" and i + 1 < n and source[i + 1] == "+":
            advance(2)
            return emit_code_punct("++")
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            advance(2)
            return emit_code_punct("--")
        advance()
        return emit_code_punct(ch)

    def lex_until_brace_close() -> None:
        depth = 1
        while i < n and depth > 0:
            sym = step_one()
            if sym == "{":
                depth += 1
            elif sym == "}":
                depth -= 1

    while i < n:
        step_one()

    return tokens


def extract_c_like_ui_segments(source: str, ext: str, default_surface: str) -> list[Segment]:
    """Extract UI string literals from C-like source files using the unified lexer."""
    cleaned = strip_imports_preserve_lines(source, ext=ext)
    tokens = lex_c_like(cleaned, ext)
    segments: list[Segment] = []
    ignored = False
    ignore_next_line = -1
    surface_override: str | None = None
    go_import_pending = False
    in_go_import_group = False

    for tok in tokens:
        if tok.kind in ("line_comment", "block_comment", "doc_block", "slash_doc"):
            ignored, ignore_next_line, surface_override = apply_directives(
                tok.raw or tok.text, tok.end_line, ignored, ignore_next_line, surface_override
            )
            continue

        if ext == ".go":
            if in_go_import_group:
                if tok.kind == "code_punct" and tok.text == ")":
                    in_go_import_group = False
                continue
            if go_import_pending:
                if tok.kind == "code_punct" and tok.text == "(":
                    go_import_pending = False
                    in_go_import_group = True
                    continue
                if tok.kind == "string":
                    go_import_pending = False
                    continue
                if tok.kind in ("code_ident", "code_punct") and tok.text in (".", "_") or tok.kind == "code_ident":
                    continue
                go_import_pending = False
            if tok.kind == "code_ident" and tok.text == "import":
                go_import_pending = True
                continue

        if tok.kind == "string":
            if tok.text and not ignored and tok.line != ignore_next_line:
                segments.append(
                    Segment(
                        location=f"L{tok.line}",
                        line=tok.line,
                        surface=surface_override or default_surface,
                        text=tok.text,
                    )
                )
    return segments


def extract_c_like_doc_segments(source: str, ext: str) -> list[Segment]:
    """Extract public doc comments from C-like source files using the unified lexer."""
    tokens = lex_c_like(source, ext)
    segments: list[Segment] = []
    ignored = False
    ignore_next_line = -1

    slash_run: list[tuple[int, str]] = []
    last_slash_line = -2

    def flush_slash_run() -> None:
        nonlocal slash_run
        if slash_run:
            segments.extend(extract_doc_block_lines(slash_run, "doc-comments"))
            slash_run = []

    for tok in tokens:
        if tok.kind == "slash_doc":
            if slash_run and tok.line > last_slash_line + 1:
                flush_slash_run()
            if not ignored and tok.line != ignore_next_line:
                slash_run.append((tok.line, tok.text))
            last_slash_line = tok.line
            continue

        flush_slash_run()

        if tok.kind in ("line_comment", "block_comment"):
            ignored, ignore_next_line, _ = apply_directives(
                tok.raw or tok.text, tok.end_line, ignored, ignore_next_line, None
            )
        elif tok.kind == "doc_block":
            if ignored or tok.line == ignore_next_line:
                continue
            doc_lines: list[tuple[int, str]] = []
            for offset, raw_ln in enumerate(tok.text.splitlines()):
                stripped = re.sub(r"^\s*\*\s?", "", raw_ln)
                doc_lines.append((tok.line + offset, stripped))
            segments.extend(extract_doc_block_lines(doc_lines, "doc-comments"))

    flush_slash_run()

    if ext == ".go":
        segments.extend(extract_go_doc_segments(source, tokens))

    return segments


def extract_go_doc_segments(source: str, tokens: list[LexToken]) -> list[Segment]:
    """Extract GoDoc blocks using real lexer tokens for scope depth and directives."""
    comment_by_line: dict[int, str] = {}
    code_tokens_by_line: dict[int, list[LexToken]] = {}
    for tok in tokens:
        if tok.kind == "line_comment" and tok.line == tok.end_line:
            comment_by_line[tok.line] = tok.raw
        elif tok.kind in ("code_ident", "code_punct"):
            code_tokens_by_line.setdefault(tok.line, []).append(tok)

    lines = source.splitlines()
    segments: list[Segment] = []
    block: list[tuple[int, str]] = []
    block_in_fence = False
    block_fence_char = ""
    block_fence_len = 0
    file_ignored = False
    file_ignore_next = -1

    # Scope stack entries: "group_paren", "group_brace", "other_paren", "other_brace".
    scope_stack: list[str] = []

    for lineno, raw_ln in enumerate(lines, start=1):
        stripped = raw_ln.strip()
        if lineno in comment_by_line and stripped.startswith("//"):
            raw_comment = comment_by_line[lineno]
            if GO_DIRECTIVE_RE.match(raw_comment):
                continue
            comment_body = raw_comment[2:].lstrip()
            if not block_in_fence:
                opened = is_valid_fence_open(comment_body)
                if opened is not None:
                    block_in_fence = True
                    block_fence_char, block_fence_len = opened
                    if not file_ignored and lineno != file_ignore_next:
                        block.append((lineno, comment_body))
                    continue
                if DIRECTIVE_RE.search(raw_comment):
                    file_ignored, file_ignore_next, _ = apply_directives(
                        raw_comment, lineno, file_ignored, file_ignore_next, None
                    )
                    continue
            else:
                close_match = FENCE_CLOSE_RE.match(comment_body)
                if (
                    close_match
                    and close_match.group(1)[0] == block_fence_char
                    and len(close_match.group(1)) >= block_fence_len
                ):
                    block_in_fence = False
            if not file_ignored and lineno != file_ignore_next:
                block.append((lineno, comment_body))
            continue

        if block:
            in_exported_group = bool(scope_stack) and scope_stack[-1] in ("group_paren", "group_brace")
            is_exported = bool(GO_EXPORTED_TOP_RE.match(raw_ln)) or (
                in_exported_group and bool(GO_EXPORTED_MEMBER_RE.match(raw_ln))
            )
            if is_exported:
                segments.extend(extract_doc_block_lines(block, "doc-comments"))
            block = []
        block_in_fence = False

        # Update Go scope stack from real lexer tokens (immune to strings and comments).
        line_toks = code_tokens_by_line.get(lineno, ())
        prev_ident = ""
        for tok in line_toks:
            if tok.kind == "code_ident":
                prev_ident = tok.text
            elif tok.kind == "code_punct":
                if tok.text == "(":
                    kind = "group_paren" if (not scope_stack and prev_ident in ("const", "var", "type")) else "other_paren"
                    scope_stack.append(kind)
                    prev_ident = ""
                elif tok.text == ")":
                    if scope_stack and scope_stack[-1].endswith("_paren"):
                        scope_stack.pop()
                    prev_ident = ""
                elif tok.text == "{":
                    kind = "group_brace" if prev_ident in ("struct", "interface") else "other_brace"
                    scope_stack.append(kind)
                    prev_ident = ""
                elif tok.text == "}":
                    if scope_stack and scope_stack[-1].endswith("_brace"):
                        scope_stack.pop()
                    prev_ident = ""

    return segments


# ---------------------------------------------------------------------------
# Unified Python extractor (AST + tokenize, Python 3.12+ raw/f-string safe)
# ---------------------------------------------------------------------------


def decode_fstring_middle(raw: str, is_raw: bool = False) -> str:
    text = raw.replace("{{", "{").replace("}}", "}")
    if is_raw:
        return text

    def _sub(match: re.Match[str]) -> str:
        seq = match.group(1)
        if seq == "n":
            return "\n"
        if seq == "t":
            return "\t"
        if seq == "r":
            return "\r"
        if seq in ("\\", "'", '"'):
            return seq
        try:
            return bytes(f"\\{seq}", "ascii").decode("unicode_escape")
        except Exception:
            return match.group(0)

    return FSTRING_ESCAPE_RE.sub(_sub, text)


def decode_python_string_token(raw: str) -> str | None:
    """Decode a Python STRING token safely, returning None for bytes literals."""
    try:
        val = ast.literal_eval(raw)
    except Exception:
        prefix_match = re.match(r"^[rRuUbBfF]*", raw)
        prefix = prefix_match.group(0).lower() if prefix_match else ""
        if "b" in prefix:
            return None
        body = raw[prefix_match.end() :] if prefix_match else raw
        for q in ('"""', "'''", '"', "'"):
            if body.startswith(q) and body.endswith(q) and len(body) >= 2 * len(q):
                return body[len(q) : -len(q)]
        return body
    if isinstance(val, bytes):
        return None
    return val if isinstance(val, str) else None


def find_python_docstrings(source: str) -> list[tuple[int, int, tuple[int, ...], str, bool]]:
    """Return (start_line, end_line, header_lines, docstring_text, is_public)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    found: list[tuple[int, int, tuple[int, ...], str, bool]] = []
    match_cls = getattr(ast, "Match", None)
    trystar_cls = getattr(ast, "TryStar", None)

    def visit_block(stmts: list[ast.stmt], parent_public: bool, header_lines: tuple[int, ...] | None) -> None:
        if header_lines is not None and stmts:
            first = stmts[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                found.append(
                    (
                        first.lineno,
                        getattr(first, "end_lineno", first.lineno),
                        header_lines,
                        first.value.value,
                        parent_public,
                    )
                )
        for stmt in stmts:
            if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = stmt.name
                is_private = name.startswith("_") and not (name.startswith("__") and name.endswith("__"))
                child_public = parent_public and not is_private
                hdrs = [stmt.lineno]
                if stmt.decorator_list:
                    hdrs.append(stmt.decorator_list[0].lineno)
                visit_block(stmt.body, child_public, tuple(hdrs))
            elif isinstance(stmt, ast.If):
                visit_block(stmt.body, parent_public, None)
                visit_block(stmt.orelse, parent_public, None)
            elif isinstance(stmt, ast.Try) or (trystar_cls is not None and isinstance(stmt, trystar_cls)):
                visit_block(stmt.body, parent_public, None)
                visit_block(stmt.orelse, parent_public, None)
                visit_block(stmt.finalbody, parent_public, None)
                for handler in stmt.handlers:
                    visit_block(handler.body, parent_public, None)
            elif match_cls is not None and isinstance(stmt, match_cls):
                for case in stmt.cases:
                    visit_block(case.body, parent_public, None)
            elif isinstance(stmt, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                visit_block(stmt.body, parent_public, None)
                if hasattr(stmt, "orelse"):
                    visit_block(stmt.orelse, parent_public, None)

    visit_block(tree.body, True, ())
    return found


def extract_python_segments(
    source: str,
    default_surface: str,
    want_ui: bool,
    want_doc_comments: bool,
) -> list[Segment]:
    """Extract UI strings (including Python 3.12+ raw/f-strings) and/or public docstrings."""
    docstrings = find_python_docstrings(source)
    doc_lines: set[int] = set()
    for start_line, end_line, _header_lines, _text, _is_public in docstrings:
        doc_lines.update(range(start_line, end_line + 1))

    fstring_start_type = getattr(tokenize, "FSTRING_START", None)
    fstring_middle_type = getattr(tokenize, "FSTRING_MIDDLE", None)
    fstring_end_type = getattr(tokenize, "FSTRING_END", None)
    segments: list[Segment] = []
    ignored_lines: set[int] = set()
    ignored = False
    ignore_next_line = -1
    surface_override: str | None = None

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        tokens = []

    total_lines = len(source.splitlines()) + 1
    comment_tokens_by_line: dict[int, list[str]] = {}
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            comment_tokens_by_line.setdefault(tok.end[0], []).append(tok.string)

    tmp_ignored = False
    tmp_ignore_next = -1
    for ln in range(1, total_lines + 1):
        if tmp_ignored or ln == tmp_ignore_next:
            ignored_lines.add(ln)
        for comment_str in comment_tokens_by_line.get(ln, ()):
            tmp_ignored, tmp_ignore_next, _ = apply_directives(comment_str, ln, tmp_ignored, tmp_ignore_next, None)

    if want_ui:
        fstring_raw_stack: list[bool] = []
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                ignored, ignore_next_line, surface_override = apply_directives(
                    tok.string, tok.end[0], ignored, ignore_next_line, surface_override
                )
            elif fstring_start_type is not None and tok.type == fstring_start_type:
                fstring_raw_stack.append("r" in tok.string.lower())
            elif fstring_end_type is not None and tok.type == fstring_end_type:
                if fstring_raw_stack:
                    fstring_raw_stack.pop()
            elif tok.type == tokenize.STRING:
                start_line = tok.start[0]
                if start_line in doc_lines or ignored or start_line == ignore_next_line:
                    continue
                decoded = decode_python_string_token(tok.string)
                if decoded:
                    segments.append(
                        Segment(
                            location=f"L{start_line}",
                            line=start_line,
                            surface=surface_override or default_surface,
                            text=decoded,
                        )
                    )
            elif fstring_middle_type is not None and tok.type == fstring_middle_type:
                start_line = tok.start[0]
                if start_line in doc_lines or ignored or start_line == ignore_next_line:
                    continue
                is_raw = fstring_raw_stack[-1] if fstring_raw_stack else False
                decoded = decode_fstring_middle(tok.string, is_raw=is_raw)
                if decoded:
                    segments.append(
                        Segment(
                            location=f"L{start_line}",
                            line=start_line,
                            surface=surface_override or default_surface,
                            text=decoded,
                        )
                    )

    if want_doc_comments:
        for start_line, end_line, header_lines, doc_text, is_public in docstrings:
            if not is_public:
                continue
            if start_line in ignored_lines or any(h in ignored_lines for h in header_lines):
                continue
            doc_text_lines = doc_text.splitlines()
            is_single_source_line = start_line == end_line
            numbered: list[tuple[int, str]] = []
            for offset, ln in enumerate(doc_text_lines):
                actual_line = start_line if is_single_source_line else min(start_line + offset, end_line)
                if actual_line in ignored_lines:
                    continue
                numbered.append((actual_line, ln))
            segments.extend(extract_doc_block_lines(numbered, "doc-comments"))

    return segments


# ---------------------------------------------------------------------------
# CommonMark-aware inline and block document parser
# ---------------------------------------------------------------------------


def _alpha_tag(prefix: str, idx: int) -> str:
    """Return a unique alphabetic placeholder (never ending in a digit)."""
    letters: list[str] = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(ord("a") + rem))
    return prefix + "".join(reversed(letters))


def is_valid_fence_open(line: str) -> tuple[str, int] | None:
    match = FENCE_OPEN_RE.match(line)
    if not match:
        return None
    marker, info = match.group(1), match.group(2)
    if marker[0] == "`" and "`" in info:
        return None
    return marker[0], len(marker)


def find_matching_backticks(text: str, start: int, count: int) -> int:
    """Find the index of the next exact-length run of `count` backticks."""
    n = len(text)
    i = start
    while i < n:
        if text[i] == "`":
            run = 1
            while i + run < n and text[i + run] == "`":
                run += 1
            if run == count:
                return i
            i += run
        else:
            i += 1
    return -1


def split_markdown_table_row(line: str) -> list[str]:
    """Split a Markdown table row into cells without splitting inside code spans or escaped pipes."""
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith(r"\|"):
        inner = inner[:-1]

    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if ch == "\\" and i + 1 < n and inner[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            ticks = 1
            while i + ticks < n and inner[i + ticks] == "`":
                ticks += 1
            close = find_matching_backticks(inner, i + ticks, ticks)
            if close != -1:
                buf.append(inner[i : close + ticks])
                i = close + ticks
                continue
            buf.append(inner[i : i + ticks])
            i += ticks
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _scan_to_closing_paren_skipping_titles(text: str, start: int) -> int:
    """Parse optional whitespace + optional CommonMark title (`"..."`, `'...'`, or `(...)`) + `)`."""
    n = len(text)
    i = start
    while i < n and text[i].isspace():
        i += 1
    if i < n and text[i] == ")":
        return i
    if i >= n or text[i] not in ('"', "'", "("):
        return -1
    opener = text[i]
    closer = ")" if opener == "(" else opener
    i += 1
    while i < n and text[i] != closer:
        if text[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if opener == "(" and text[i] == "(":
            return -1
        i += 1
    if i >= n or text[i] != closer:
        return -1
    i += 1
    while i < n and text[i].isspace():
        i += 1
    return i if (i < n and text[i] == ")") else -1


def parse_link_destination(text: str, start: int) -> tuple[str, int] | None:
    """Parse `(target [title])` starting at `(` with balanced parens, `<...>`, and CommonMark titles."""
    n = len(text)
    if start >= n or text[start] != "(":
        return None
    i = start + 1
    while i < n and text[i].isspace():
        i += 1
    if i >= n:
        return None

    if text[i] == "<":
        end_angle = text.find(">", i + 1)
        if end_angle == -1:
            return None
        target = text[i + 1 : end_angle].strip()
        close_paren = _scan_to_closing_paren_skipping_titles(text, end_angle + 1)
        if close_paren == -1:
            return None
        return target, close_paren + 1

    depth = 1
    dest_chars: list[str] = []
    while i < n and depth > 0:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            dest_chars.append(text[i + 1])
            i += 2
            continue
        if ch == "(":
            depth += 1
            dest_chars.append(ch)
            i += 1
            continue
        if ch == ")":
            depth -= 1
            if depth == 0:
                return "".join(dest_chars).strip(), i + 1
            dest_chars.append(ch)
            i += 1
            continue
        if ch.isspace():
            if depth != 1:
                return None
            close_paren = _scan_to_closing_paren_skipping_titles(text, i + 1)
            if close_paren == -1:
                return None
            return "".join(dest_chars).strip(), close_paren + 1
        dest_chars.append(ch)
        i += 1
    return None


def parse_markdown_inline(
    raw_line: str,
    lineno: int,
    preserve_code_text: bool = False,
) -> tuple[str, list[LinkRef], list[str], bool]:
    """Single-pass CommonMark-aware inline scanner.

    Returns (prose_text, links, comment_texts, opens_multiline_comment).
    """
    out: list[str] = []
    links: list[LinkRef] = []
    comments: list[str] = []
    opens_multiline = False
    code_idx = 0
    n = len(raw_line)
    i = 0

    while i < n:
        ch = raw_line[i]

        # 1. Exact-length CommonMark inline code spans (never cross HTML comments).
        if ch == "`":
            ticks = 1
            while i + ticks < n and raw_line[i + ticks] == "`":
                ticks += 1
            close = find_matching_backticks(raw_line, i + ticks, ticks)
            if close != -1:
                inner = raw_line[i + ticks : close].strip()
                if preserve_code_text:
                    out.append(inner)
                else:
                    out.append(_alpha_tag("code", code_idx))
                    code_idx += 1
                i = close + ticks
                continue
            out.append(raw_line[i : i + ticks])
            i += ticks
            continue

        # 2. HTML comments (single-line or opening multi-line).
        if raw_line.startswith("<!--", i):
            end_comment = raw_line.find("-->", i + 4)
            if end_comment != -1:
                comments.append(raw_line[i : end_comment + 3])
                i = end_comment + 3
                continue
            comments.append(raw_line[i:])
            opens_multiline = True
            break

        # 3. Autolinks <https://...> / <mailto:...>.
        if ch == "<":
            auto_match = AUTOLINK_RE.match(raw_line, i)
            if auto_match:
                out.append(_alpha_tag("code", code_idx))
                code_idx += 1
                i = auto_match.end()
                continue
            tag_match = HTML_TAG_RE.match(raw_line, i)
            if tag_match:
                out.append(" ")
                i = tag_match.end()
                continue

        # 4. Inline Javadoc {@code ...} / {@literal ...}.
        if ch == "{":
            jdoc_match = JAVADOC_INLINE_CODE_RE.match(raw_line, i)
            if jdoc_match:
                out.append(_alpha_tag("code", code_idx))
                code_idx += 1
                i = jdoc_match.end()
                continue

        # 5. Markdown links and images [label](dest) / ![alt](dest), preserving nested links.
        if ch == "[" or (ch == "!" and i + 1 < n and raw_line[i + 1] == "["):
            label_start = i + 2 if ch == "!" else i + 1
            j = label_start
            bracket_depth = 1
            while j < n and bracket_depth > 0:
                if raw_line[j] == "`":
                    ticks = 1
                    while j + ticks < n and raw_line[j + ticks] == "`":
                        ticks += 1
                    close = find_matching_backticks(raw_line, j + ticks, ticks)
                    j = (close + ticks) if close != -1 else (j + ticks)
                    continue
                if raw_line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if raw_line[j] == "[":
                    bracket_depth += 1
                elif raw_line[j] == "]":
                    bracket_depth -= 1
                    if bracket_depth == 0:
                        break
                j += 1
            if bracket_depth == 0 and j + 1 < n and raw_line[j + 1] == "(":
                parsed_dest = parse_link_destination(raw_line, j + 1)
                if parsed_dest is not None:
                    dest, after_paren = parsed_dest
                    label_raw = raw_line[label_start:j]
                    label_prose, label_links, label_comments, _ = parse_markdown_inline(
                        label_raw, lineno, preserve_code_text=preserve_code_text
                    )
                    links.extend(label_links)
                    links.append(LinkRef(line=lineno, raw_target=dest, raw_line=raw_line.strip()))
                    comments.extend(label_comments)
                    out.append(label_prose)
                    i = after_paren
                    continue

        # 6. HTML entities (&amp;, &lt;, &#39;, etc.) so ';' never triggers semicolon-chain.
        if ch == "&":
            ent_match = HTML_ENTITY_RE.match(raw_line, i)
            if ent_match:
                out.append(" ")
                i = ent_match.end()
                continue

        out.append(ch)
        i += 1

    prose = "".join(out)
    prose = re.sub(r"(\*\*|__)(.+?)\1", r"\2", prose)
    prose = re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"\1", prose)
    prose = re.sub(r"\s+", " ", prose).strip()
    return prose, links, comments, opens_multiline


def extract_doc_block_lines(lines: list[tuple[int, str]], surface: str) -> list[Segment]:
    """Extract prose segments from doc-comment lines, skipping fences, directives, and doctests."""
    segments: list[Segment] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_doctest = False
    ignored = False
    ignore_next_line = -1

    for lineno, raw_line in lines:
        if not in_fence:
            opened = is_valid_fence_open(raw_line)
            if opened is not None:
                in_fence = True
                fence_char, fence_len = opened
                continue
        else:
            close_match = FENCE_CLOSE_RE.match(raw_line)
            if close_match and close_match.group(1)[0] == fence_char and len(close_match.group(1)) >= fence_len:
                in_fence = False
            continue

        if DIRECTIVE_RE.search(raw_line):
            ignored, ignore_next_line, _ = apply_directives(raw_line, lineno, ignored, ignore_next_line, None)
            continue

        stripped = raw_line.strip()
        if stripped.startswith(">>>"):
            in_doctest = True
            continue
        if in_doctest:
            if not stripped:
                in_doctest = False
                continue
            if stripped.startswith("...") or not stripped.startswith(("@", "#")):
                continue
            in_doctest = False

        if ignored or lineno == ignore_next_line:
            continue
        if not stripped or HR_RE.match(stripped) or TABLE_SEP_RE.match(stripped):
            continue

        cleaned = stripped
        if cleaned.startswith("@"):
            if JSDOC_IDENT_TAG_RE.match(cleaned):
                cleaned = JSDOC_IDENT_TAG_RE.sub("", cleaned).strip()
            else:
                cleaned = JSDOC_PROSE_TAG_RE.sub("", cleaned).strip()
        cleaned = HEADING_RE.sub(r"\2", cleaned)
        cleaned = LIST_PREFIX_RE.sub("", cleaned)
        cleaned = BLOCKQUOTE_PREFIX_RE.sub("", cleaned)
        prose, _, _, _ = parse_markdown_inline(cleaned, lineno)
        if prose:
            segments.append(
                Segment(location=f"L{lineno}", line=lineno, surface=surface, text=prose, raw_text=stripped)
            )
    return segments


def detect_yaml_frontmatter_end(lines: list[str]) -> int:
    """Return index of first body line after valid YAML frontmatter, or 0 if none."""
    if not lines or lines[0].strip() != "---":
        return 0
    has_yaml_key = False
    for idx in range(1, len(lines)):
        stripped = lines[idx].strip()
        if stripped in ("---", "..."):
            return (idx + 1) if has_yaml_key else 0
        if YAML_KEY_LINE_RE.match(lines[idx]):
            has_yaml_key = True
    return 0


def extract_doc_segments(
    source: str,
    file_path: Path,
    default_surface: str,
    exclude_sections: list[str],
    check_links: bool,
    allow: list[str],
) -> tuple[list[Segment], list[Finding]]:
    """Extract prose segments and relative-link findings from Markdown, MDX, RST, or text docs."""
    if source.startswith("\ufeff"):
        source = source[1:]
    lines = source.splitlines()
    ext = file_path.suffix.lower()
    is_markdown = ext in MARKDOWN_EXTS
    excluded_titles = {s.strip().lower() for s in exclude_sections if str(s).strip()}

    segments: list[Segment] = []
    link_findings: list[Finding] = []
    file_label = normalize_rel_path(file_path)

    idx = detect_yaml_frontmatter_end(lines) if is_markdown else 0
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_html_comment = False
    mdx_block_mode: str | None = None  # "import" or "decl_export"
    mdx_brace_depth = 0
    rst_skip_indent: int | None = None
    ignored = False
    ignore_next_line = -1
    surface_override: str | None = None
    skip_section_level: int | None = None

    while idx < len(lines):
        lineno = idx + 1
        raw_line = lines[idx]
        idx += 1

        if in_html_comment:
            end_pos = raw_line.find("-->")
            if end_pos == -1:
                if skip_section_level is None:
                    ignored, ignore_next_line, surface_override = apply_directives(
                        raw_line, lineno, ignored, ignore_next_line, surface_override
                    )
                continue
            comment_part = raw_line[: end_pos + 3]
            if skip_section_level is None:
                ignored, ignore_next_line, surface_override = apply_directives(
                    comment_part, lineno, ignored, ignore_next_line, surface_override
                )
            in_html_comment = False
            trailing = raw_line[end_pos + 3 :]
            if not trailing.strip():
                continue
            raw_line = trailing

        if not in_fence:
            opened = is_valid_fence_open(raw_line)
            if opened is not None:
                in_fence = True
                fence_char, fence_len = opened
                continue
        else:
            close_match = FENCE_CLOSE_RE.match(raw_line)
            if close_match and close_match.group(1)[0] == fence_char and len(close_match.group(1)) >= fence_len:
                in_fence = False
            continue

        stripped = raw_line.strip()

        # RST indented code directives (.. code-block::, .. literalinclude::, etc.).
        if ext == ".rst":
            if rst_skip_indent is not None:
                if not stripped:
                    continue
                curr_indent = len(raw_line) - len(raw_line.lstrip())
                if curr_indent > rst_skip_indent:
                    continue
                rst_skip_indent = None
            rst_match = RST_CODE_DIRECTIVE_RE.match(raw_line)
            if rst_match:
                rst_skip_indent = len(rst_match.group(1))
                continue
            if stripped.startswith(".. "):
                continue

        # MDX top-level single-line or multi-line import/export blocks.
        if ext == ".mdx":
            if mdx_block_mode is not None:
                mdx_brace_depth += raw_line.count("{") - raw_line.count("}")
                if mdx_block_mode == "decl_export":
                    if mdx_brace_depth <= 0:
                        mdx_block_mode = None
                        mdx_brace_depth = 0
                else:
                    if mdx_brace_depth <= 0 and (
                        ";" in raw_line or re.search(r"\bfrom\s+['\"][^'\"]+['\"]", raw_line) or not stripped
                    ):
                        mdx_block_mode = None
                        mdx_brace_depth = 0
                continue
            if re.match(r"^\s*(?:import|export)\s+", raw_line):
                mdx_brace_depth = raw_line.count("{") - raw_line.count("}")
                if MDX_DECL_EXPORT_RE.match(raw_line):
                    if mdx_brace_depth > 0:
                        mdx_block_mode = "decl_export"
                elif mdx_brace_depth > 0 or (
                    raw_line.lstrip().startswith("import") and "from" not in raw_line and not re.search(r"['\"]", raw_line)
                ):
                    mdx_block_mode = "import"
                continue

        # Track Markdown sections before evaluating directives so excluded sections never leak state.
        heading_match = HEADING_RE.match(raw_line) if is_markdown else None
        if heading_match:
            level = len(heading_match.group(1))
            title, _, _, _ = parse_markdown_inline(heading_match.group(2), lineno, preserve_code_text=True)
            if skip_section_level is not None and level <= skip_section_level:
                skip_section_level = None
            if title.lower() in excluded_titles:
                skip_section_level = level
                continue

        if skip_section_level is not None:
            _, _, _, opens_mc = parse_markdown_inline(raw_line, lineno)
            if opens_mc:
                in_html_comment = True
            continue

        if not stripped:
            continue
        if is_markdown and (TABLE_SEP_RE.match(raw_line) or HR_RE.match(raw_line) or REF_LINK_DEF_RE.match(raw_line)):
            continue

        _, line_links, comment_texts, opens_mc = parse_markdown_inline(raw_line, lineno)
        if opens_mc:
            in_html_comment = True
        for comment_text in comment_texts:
            ignored, ignore_next_line, surface_override = apply_directives(
                comment_text, lineno, ignored, ignore_next_line, surface_override
            )

        if ignored or lineno == ignore_next_line:
            continue

        active_surface = surface_override or default_surface

        if is_markdown and check_links:
            for ref in line_links:
                raw_target = ref.raw_target
                if not raw_target or raw_target in allow:
                    continue
                if raw_target.startswith(("#", "//", "/")) or URI_SCHEME_RE.match(raw_target):
                    continue
                if "${" in raw_target or ("{" in raw_target and "}" in raw_target):
                    continue
                path_part = raw_target.split("#", 1)[0].split("?", 1)[0]
                if not path_part:
                    continue
                decoded = urllib.parse.unquote(path_part)
                resolved = (file_path.parent / decoded).resolve()
                if not resolved.exists():
                    link_findings.append(
                        Finding(
                            file=file_label,
                            line=lineno,
                            location=f"L{lineno}",
                            surface=active_surface,
                            rule_id="broken-relative-link",
                            rule_name=f"relative link target not found: {raw_target}",
                            text=ref.raw_line,
                        )
                    )

        if is_markdown and stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            cells = split_markdown_table_row(raw_line)
            for col_idx, cell in enumerate(cells, start=1):
                prose, _, _, _ = parse_markdown_inline(cell, lineno)
                if prose:
                    segments.append(
                        Segment(
                            location=f"L{lineno}:C{col_idx}",
                            line=lineno,
                            surface=active_surface,
                            text=prose,
                            raw_text=cell,
                        )
                    )
            continue

        line_body = heading_match.group(2) if heading_match else raw_line
        line_body = LIST_PREFIX_RE.sub("", line_body)
        line_body = BLOCKQUOTE_PREFIX_RE.sub("", line_body)
        prose, _, _, _ = parse_markdown_inline(line_body, lineno)
        if prose:
            segments.append(
                Segment(
                    location=f"L{lineno}",
                    line=lineno,
                    surface=active_surface,
                    text=prose,
                    raw_text=stripped,
                )
            )

    return segments, link_findings


def extract_json_literals(source: str, rel_path: str, default_surface: str) -> list[Segment]:
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{rel_path}: invalid JSON (line {exc.lineno}): {exc.msg}") from exc

    segments: list[Segment] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                walk(v, f"{path}[{idx}]")
        elif isinstance(node, str):
            segments.append(Segment(location=path or "$", line=1, surface=default_surface, text=node))

    walk(data, "")
    return segments


# ---------------------------------------------------------------------------
# Rule evaluation engine
# ---------------------------------------------------------------------------


def is_prose_like(text: str) -> bool:
    """True if text looks like human-readable prose rather than a bare path or glob."""
    stripped = text.strip()
    if not stripped or not any(ch.isalpha() for ch in stripped):
        return False
    if stripped.startswith(("./", "../", "**/")) and " " not in stripped:
        return False
    return True


def has_prose_structure(text: str) -> bool:
    """True if text contains multi-word spacing or non-space-delimited script letters (e.g. CJK)."""
    stripped = text.strip()
    if " " in stripped:
        return True
    return sum(1 for ch in stripped if ord(ch) > 127 and ch.isalpha()) >= 2


def apply_allowlist(text: str, allow: list[str]) -> str:
    """Replace allowed phrases in a single pass with unique alphabetic tokens."""
    ordered = sorted({p for p in allow if p}, key=len, reverse=True)
    if not ordered:
        return text
    pattern = re.compile("|".join(re.escape(p) for p in ordered))
    counter = 0

    def _replace(_match: re.Match[str]) -> str:
        nonlocal counter
        token = _alpha_tag("allow", counter)
        counter += 1
        return token

    return pattern.sub(_replace, text)


def compile_terminology_rules(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for entry in entries:
        prefer = str(entry.get("prefer", "")).strip()
        avoids = entry.get("avoid", [])
        surfaces = entry.get("surfaces") or list(ALL_SURFACES)
        case_sensitive = bool(entry.get("caseSensitive", False))
        flags = "" if case_sensitive else "i"
        for term in avoids:
            term_str = str(term).strip()
            if not term_str:
                continue
            escaped = re.escape(term_str)
            prefix = r"(?<![A-Za-z0-9_])" if re.match(r"^[A-Za-z0-9_]", term_str) else ""
            suffix = r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", term_str) else ""
            rules.append(
                {
                    "id": "terminology",
                    "name": f"inconsistent term '{term_str}' (use '{prefer}')",
                    "pattern": f"{prefix}{escaped}{suffix}",
                    "flags": flags,
                    "surfaces": surfaces,
                }
            )
    return rules


def check_segments(
    file_label: str,
    segments: Iterable[Segment],
    rules: list[dict[str, Any]],
    allow: list[str],
    ui_max_words: int | None,
    docs_max_words: int | None,
    check_long_sentences: bool,
) -> list[Finding]:
    compiled = []
    for r in rules:
        surfaces = set(r.get("surfaces") or ALL_SURFACES)
        unknown = surfaces - ALLOWED_SURFACE_SET
        if unknown:
            raise ValueError(f"Unknown surface(s) in rule {r.get('id', '?')!r}: {', '.join(sorted(unknown))}")
        compiled.append(
            (
                r["id"],
                r["name"],
                re.compile(r["pattern"], compile_flags(r.get("flags", ""))),
                r.get("prose_only") in (True, "true"),
                surfaces,
            )
        )

    findings: list[Finding] = []
    for seg in segments:
        if not is_prose_like(seg.text):
            continue
        cleaned = apply_allowlist(seg.text, allow)
        display_text = (seg.raw_text or seg.text).replace("\n", "\\n")

        for rule_id, rule_name, regex, prose_only, surfaces in compiled:
            if seg.surface not in surfaces:
                continue
            if prose_only and not has_prose_structure(cleaned):
                continue
            if regex.search(cleaned):
                findings.append(
                    Finding(
                        file=file_label,
                        line=seg.line,
                        location=seg.location,
                        surface=seg.surface,
                        rule_id=rule_id,
                        rule_name=rule_name,
                        text=display_text,
                    )
                )

        if check_long_sentences:
            word_limit = ui_max_words if seg.surface == "ui" else docs_max_words
            if word_limit is not None and word_limit > 0:
                for sentence in re.split(r"(?<=[.!?])\s+|\n+", cleaned):
                    words = WORD_RE.findall(sentence)
                    if len(words) > word_limit:
                        findings.append(
                            Finding(
                                file=file_label,
                                line=seg.line,
                                location=seg.location,
                                surface=seg.surface,
                                rule_id="long-sentence",
                                rule_name=f"sentence has {len(words)} words (limit {word_limit})",
                                text=sentence.strip(),
                            )
                        )
    return findings


def iter_files(targets: list[str], exclude_paths: list[str]) -> list[Path]:
    found: list[Path] = []
    for target in targets:
        p = Path(target)
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {target}. Verify the path and try again.")
        if p.is_file():
            if not is_path_excluded(normalize_rel_path(p), exclude_paths):
                found.append(p)
        else:
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in DEFAULT_EXCLUDED_DIRS)
                for name in sorted(files):
                    fp = Path(root) / name
                    if fp.suffix.lower() not in SUPPORTED_EXTS:
                        continue
                    if is_path_excluded(normalize_rel_path(fp), exclude_paths):
                        continue
                    found.append(fp)
    return found


def resolve_default_surface(ext: str, surface_mode: str) -> str:
    if surface_mode != "auto":
        return surface_mode
    if ext in DOC_EXTS:
        return "docs"
    return "ui"


def scan_files(
    targets: list[str],
    config: dict[str, Any] | None = None,
    max_words: int | None = None,
    surface: str = "auto",
    include_doc_comments: bool = False,
    check_links: bool = True,
) -> list[Finding]:
    if max_words is not None and (isinstance(max_words, bool) or max_words <= 0):
        raise ValueError("Option '--max-words' must be a positive integer.")

    cfg = validate_config(config) if config is not None else {}
    disabled = set(cfg.get("disableRules", []))
    rules = [r for r in DEFAULT_RULES if r["id"] not in disabled]
    for extra in cfg.get("extraRules", []):
        if extra["id"] not in disabled:
            rules.append(extra)
    if "terminology" not in disabled:
        rules.extend(compile_terminology_rules(list(cfg.get("terminology", []))))

    allow = list(cfg.get("allow", []))
    exclude_blocks = list(cfg.get("excludeBlocks", []))
    exclude_sections = list(cfg.get("excludeSections", []))
    exclude_paths = list(cfg.get("excludePaths", []))

    base_max = max_words if max_words is not None else cfg.get("maxWords")
    ui_max_words = max_words if max_words is not None else cfg.get("uiMaxWords", base_max)
    docs_max_words = max_words if max_words is not None else cfg.get("docsMaxWords", base_max)
    effective_check_links = check_links and ("broken-relative-link" not in disabled)
    check_long_sentences = "long-sentence" not in disabled

    all_findings: list[Finding] = []
    for fp in iter_files(targets, exclude_paths):
        rel = normalize_rel_path(fp)
        try:
            source = fp.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"{rel}: could not read UTF-8 file: {exc}") from exc

        source = strip_excluded_blocks(source, rel, exclude_blocks)
        ext = fp.suffix.lower()
        default_surface = resolve_default_surface(ext, surface)

        segments: list[Segment] = []
        file_findings: list[Finding] = []
        if ext in DOC_EXTS:
            if surface == "doc-comments":
                continue
            doc_segments, link_findings = extract_doc_segments(
                source,
                fp,
                default_surface,
                exclude_sections,
                check_links=effective_check_links,
                allow=allow,
            )
            segments.extend(doc_segments)
            file_findings.extend(link_findings)
        elif ext in LOCALE_EXTS:
            if surface == "doc-comments":
                continue
            segments.extend(extract_json_literals(source, rel, default_surface))
        elif ext == ".py":
            segments.extend(
                extract_python_segments(
                    source,
                    default_surface=default_surface,
                    want_ui=(surface != "doc-comments"),
                    want_doc_comments=(surface == "doc-comments" or include_doc_comments),
                )
            )
        elif ext in C_LIKE_EXTS:
            if surface != "doc-comments":
                segments.extend(extract_c_like_ui_segments(source, ext, default_surface))
            if surface == "doc-comments" or include_doc_comments:
                segments.extend(extract_c_like_doc_segments(source, ext))
        else:
            if surface == "doc-comments":
                continue
            segments.extend(
                Segment(location=f"L{idx}", line=idx, surface=default_surface, text=ln)
                for idx, ln in enumerate(source.splitlines(), start=1)
                if ln.strip()
            )

        file_findings.extend(
            check_segments(
                rel,
                segments,
                rules,
                allow,
                ui_max_words,
                docs_max_words,
                check_long_sentences=check_long_sentences,
            )
        )
        file_findings.sort(key=lambda f: f.line)
        all_findings.extend(file_findings)
    return all_findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan UI copy, developer docs, and public doc comments against plain-language rules."
    )
    parser.add_argument("targets", nargs="+", help="Files or directories to scan.")
    parser.add_argument(
        "--surface",
        choices=("auto", "ui", "docs", "doc-comments"),
        default="auto",
        help="Target text surface (default: auto maps code/json to ui and docs to docs).",
    )
    parser.add_argument(
        "--include-doc-comments",
        action="store_true",
        help="Also scan public JSDoc/TSDoc, docstrings, GoDoc, and Rustdoc comments in code files.",
    )
    parser.add_argument(
        "--config",
        help="Optional JSON config with terminology, extraRules, disableRules, allow, excludeBlocks, excludeSections, excludePaths, and word limits.",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        default=None,
        help="Flag sentences exceeding N words across all scanned surfaces.",
    )
    parser.add_argument(
        "--no-link-check",
        action="store_true",
        help="Skip relative Markdown link checks.",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format (default: text).")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
        findings = scan_files(
            args.targets,
            config=config,
            max_words=args.max_words,
            surface=args.surface,
            include_doc_comments=args.include_doc_comments,
            check_links=not args.no_link_check,
        )
    except (OSError, ValueError, json.JSONDecodeError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f.file}:{f.location} [{f.surface}] [{f.rule_id}] {f.rule_name}")
            print(f"  {f.text}")
        if not findings:
            print("OK: 0 findings.")
        else:
            word = "issue" if len(findings) == 1 else "issues"
            print(f"\nFound {len(findings)} {word}.")

    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
