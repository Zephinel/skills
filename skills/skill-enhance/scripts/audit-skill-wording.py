#!/usr/bin/env python3
"""Zero-dependency wording, terminology, and clarity auditor for Agent Skills.

Inspects skill discovery metadata, Markdown instructions/references, and
(optionally) user-facing strings in bundled scripts against plain-language
rules, skill-specific terminology maps, and relative-link truth checks.

Usage:
  python3 audit-skill-wording.py <skill_dir_or_file> [...]
  python3 audit-skill-wording.py --config wording-audit.json --include-scripts ./skills/my-skill
  python3 audit-skill-wording.py --max-words 30 --format json ./skills/my-skill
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
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

ALL_SURFACES = ("discovery", "instruction", "user-facing")
ALLOWED_SURFACE_SET = set(ALL_SURFACES)

ALLOWED_CONFIG_KEYS = {
    "terminology",
    "extraRules",
    "disableRules",
    "allow",
    "excludeSections",
    "excludePaths",
    "maxWords",
    "userFacingMaxWords",
}
ALLOWED_EXTRA_RULE_KEYS = {"id", "name", "pattern", "flags", "prose_only", "surfaces"}
ALLOWED_TERMINOLOGY_KEYS = {"prefer", "avoid", "caseSensitive", "surfaces"}

DEFAULT_EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    "evals",
    "eval-workspace",
    "memory",
}

# skill-wording: ignore-start
DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "id": "modal-may",
        "name": "ambiguous modal 'may' (use 'can' for ability/permission or 'possibly' for chance)",
        "pattern": r"\bmay\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "future-conditional",
        "name": "future/conditional tense (prefer present tense over 'would'/'will')",
        "pattern": r"\b(would|will)\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "vague-directive",
        "name": "vague directive (replace filler with a concrete rule or default)",
        "pattern": (
            r"\b(handle\s+[a-z]+\s+appropriately|follow\s+best\s+practices|"
            r"as\s+appropriate|where\s+appropriate|properly\s+handle)\b|"
            r"(?:适当处理|妥善处理|按最佳实践处理|视情况处理)"
        ),
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "phrasal-verb",
        "name": "phrasal verb (prefer a single plain verb)",
        "pattern": r"\b(written over|go back to|come back|sends data out|let in|keep out|go through|came in|take out)\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "coined-phrase",
        "name": "coined or unnatural phrase",
        "pattern": r"\b(needs your ok|kept closed|files of passwords|passwords and keys open)\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "garden-path",
        "name": "garden-path phrasing",
        "pattern": r"\b(read before apply|each time keeps)\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "non-native",
        "name": "non-native collocation or literal translation",
        "pattern": r"\b(settings from before|to any place|can be written|needs more than \d+|from nothing|shortened form)\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "jargon",
        "name": "technical jargon in user-facing copy",
        "pattern": r"\b(consent|configured|hostname|exempt)\b",
        "flags": "i",
        "surfaces": ["user-facing"],
    },
    {
        "id": "semicolon-chain",
        "name": "semicolon joining statements (split into separate sentences)",
        "pattern": r"[;；](?=\s*\S)",
        "flags": "",
        "prose_only": True,
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "double-punctuation",
        "name": "double punctuation",
        "pattern": r"(?<!\.)\.\.(?!\.)|\.\)\.|!\.|\?\.|。）。|。。",
        "flags": "",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
    {
        "id": "repeated-word",
        "name": "repeated consecutive word",
        "pattern": r"\b([A-Za-z]{2,})\s+\1\b",
        "flags": "i",
        "surfaces": ["discovery", "instruction", "user-facing"],
    },
]
# skill-wording: ignore-end

DIRECTIVE_TOKEN_RE = re.compile(
    r"skill-wording:\s*(ignore-next-line|ignore-start|ignore-end|surface=(?:discovery|instruction|user-facing|reset))\b"
)
FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{1,}:?\s*\|)+\s*(?::?-{1,}:?\s*\|?)?\s*$|^\s*\|\s*:?-{1,}:?\s*\|\s*$")
LIST_PREFIX_RE = re.compile(r"^\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
BLOCK_SCALAR_RE = re.compile(r"^[>|](?:[+-]?\d*|\d*[+-]?)(?:\s+#.*)?$")
SHELL_VAR_RE = re.compile(r"\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*")
MAX_DESCRIPTION_CHARS = 1024


@dataclass(frozen=True)
class Segment:
    location: str
    line: int
    surface: str
    text: str
    raw_text: str
    placeholders: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    location: str
    surface: str
    rule_id: str
    rule_name: str
    text: str


@dataclass(frozen=True)
class CompiledRule:
    rule_id: str
    rule_name: str
    regex: re.Pattern[str]
    prose_only: bool
    surfaces: frozenset[str]


def pluralize(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def compile_flags(flag_str: str) -> int:
    flags = 0
    if "i" in flag_str:
        flags |= re.IGNORECASE
    if "m" in flag_str:
        flags |= re.MULTILINE
    if "s" in flag_str:
        flags |= re.DOTALL
    return flags


def is_prose_like(text: str) -> bool:
    stripped = text.strip()
    if not stripped or not any(ch.isalpha() for ch in stripped):
        return False
    if stripped.startswith(("./", "../", "**/", "/", "http://", "https://")) and " " not in stripped:
        return False
    return True


def has_prose_structure(text: str) -> bool:
    stripped = text.strip()
    if " " in stripped:
        return True
    return sum(1 for ch in stripped if ord(ch) > 127 and ch.isalpha()) >= 2


# ---------------------------------------------------------------------------
# Primitive 1: Unified CommonMark backtick-span and Markdown lexing helpers
# ---------------------------------------------------------------------------


def find_code_span_end(text: str, start: int) -> int:
    """Given text[start] == '`', return index past the exact-length closing ticks, or -1."""
    n = len(text)
    open_end = start
    while open_end < n and text[open_end] == "`":
        open_end += 1
    tick_len = open_end - start
    pos = open_end
    while pos < n:
        if text[pos] == "`":
            run_end = pos
            while run_end < n and text[run_end] == "`":
                run_end += 1
            if (run_end - pos) == tick_len:
                return run_end
            pos = run_end
        else:
            pos += 1
    return -1


def replace_code_spans_with_tokens(
    text: str,
    prefix: str = "CODE",
) -> tuple[str, list[tuple[str, str]]]:
    """Replace exact-length inline code spans (outside \\ escapes) with indexed tokens."""
    out: list[str] = []
    placeholders: list[tuple[str, str]] = []
    n = len(text)
    i = 0
    counter = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        if text[i] == "`":
            end = find_code_span_end(text, i)
            if end != -1:
                token = f"{prefix}{counter}"
                counter += 1
                placeholders.append((token, text[i:end]))
                out.append(token)
                i = end
                continue
            run_end = i
            while run_end < n and text[run_end] == "`":
                run_end += 1
            out.append(text[i:run_end])
            i = run_end
            continue
        out.append(text[i])
        i += 1
    return "".join(out), placeholders


def extract_markdown_comment_directives(
    line: str,
    in_html_comment: bool,
) -> tuple[list[str], str, bool]:
    """Extract directives from real HTML comments only (respecting exact code spans and \\ escapes)."""
    directives: list[str] = []
    out: list[str] = []
    n = len(line)
    i = 0
    while i < n:
        if in_html_comment:
            close_idx = line.find("-->", i)
            if close_idx == -1:
                directives.extend(DIRECTIVE_TOKEN_RE.findall(line[i:]))
                return directives, "".join(out), True
            directives.extend(DIRECTIVE_TOKEN_RE.findall(line[i:close_idx]))
            in_html_comment = False
            i = close_idx + 3
            continue
        if line[i] == "\\" and i + 1 < n:
            out.append(line[i : i + 2])
            i += 2
            continue
        if line[i] == "`":
            end = find_code_span_end(line, i)
            if end != -1:
                out.append(line[i:end])
                i = end
                continue
            run_end = i
            while run_end < n and line[run_end] == "`":
                run_end += 1
            out.append(line[i:run_end])
            i = run_end
            continue
        if line.startswith("<!--", i):
            close_idx = line.find("-->", i + 4)
            if close_idx == -1:
                directives.extend(DIRECTIVE_TOKEN_RE.findall(line[i + 4 :]))
                return directives, "".join(out), True
            directives.extend(DIRECTIVE_TOKEN_RE.findall(line[i + 4 : close_idx]))
            i = close_idx + 3
            continue
        out.append(line[i])
        i += 1
    return directives, "".join(out), in_html_comment


def _consume_link_title_and_close(line: str, pos: int) -> int:
    """From pos after a link destination, consume optional quoted title and return index of ')', or -1."""
    n = len(line)
    while pos < n and line[pos].isspace():
        pos += 1
    if pos < n and line[pos] == ")":
        return pos
    if pos < n and line[pos] in ('"', "'"):
        quote = line[pos]
        pos += 1
        while pos < n and line[pos] != quote:
            if line[pos] == "\\" and pos + 1 < n:
                pos += 2
            else:
                pos += 1
        if pos >= n or line[pos] != quote:
            return -1
        pos += 1
        while pos < n and line[pos].isspace():
            pos += 1
        if pos < n and line[pos] == ")":
            return pos
    return -1


def iter_markdown_links(line: str, recursive: bool = False) -> list[tuple[int, int, str, str]]:
    """Return list of (start, end, label, raw_target) for Markdown links outside exact code spans."""
    results: list[tuple[int, int, str, str]] = []
    n = len(line)
    i = 0
    while i < n:
        if line[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if line[i] == "`":
            end = find_code_span_end(line, i)
            if end != -1:
                i = end
                continue
            while i < n and line[i] == "`":
                i += 1
            continue
        start = i
        if line[i] == "!" and i + 1 < n and line[i + 1] == "[":
            i += 1
        if line[i] != "[":
            i += 1
            continue
        j = i + 1
        depth = 1
        while j < n and depth > 0:
            if line[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if line[j] == "`":
                end = find_code_span_end(line, j)
                if end != -1:
                    j = end
                    continue
                while j < n and line[j] == "`":
                    j += 1
                continue
            if line[j] == "[":
                depth += 1
            elif line[j] == "]":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        if depth != 0 or j + 1 >= n or line[j + 1] != "(":
            i += 1
            continue
        label = line[i + 1 : j]
        k = j + 2
        while k < n and line[k].isspace():
            k += 1
        if k >= n:
            i += 1
            continue
        if line[k] == "<":
            close_angle = line.find(">", k + 1)
            if close_angle == -1:
                i += 1
                continue
            raw_target = line[k + 1 : close_angle].strip()
            close_paren = _consume_link_title_and_close(line, close_angle + 1)
            if close_paren == -1:
                i += 1
                continue
            results.append((start, close_paren + 1, label, raw_target))
            if recursive and "[" in label:
                label_offset = i + 1
                results.extend(
                    (label_offset + s, label_offset + e, inner_lbl, inner_tgt)
                    for s, e, inner_lbl, inner_tgt in iter_markdown_links(label, recursive=True)
                )
            i = close_paren + 1
            continue
        dest_start = k
        paren_depth = 0
        while k < n:
            ch = line[k]
            if ch == "\\" and k + 1 < n:
                k += 2
                continue
            if ch.isspace() and paren_depth == 0:
                break
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                if paren_depth == 0:
                    break
                paren_depth -= 1
            k += 1
        if paren_depth != 0:
            i += 1
            continue
        raw_target = line[dest_start:k].strip()
        close_paren = _consume_link_title_and_close(line, k)
        if close_paren == -1:
            i += 1
            continue
        results.append((start, close_paren + 1, label, raw_target))
        if recursive and "[" in label:
            label_offset = i + 1
            results.extend(
                (label_offset + s, label_offset + e, inner_lbl, inner_tgt)
                for s, e, inner_lbl, inner_tgt in iter_markdown_links(label, recursive=True)
            )
        i = close_paren + 1
    return results


def replace_markdown_links_with_labels(text: str) -> str:
    links = iter_markdown_links(text, recursive=False)
    if not links:
        return text
    out: list[str] = []
    pos = 0
    for start, end, label, _target in links:
        out.append(text[pos:start])
        out.append(replace_markdown_links_with_labels(label))
        pos = end
    out.append(text[pos:])
    return "".join(out)


def scrub_markdown_prose(text: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Strip HTML comments (code-aware), link URLs, and inline code in canonical lexical order."""
    _dirs, no_comments, _in_comment = extract_markdown_comment_directives(text, False)
    no_links = replace_markdown_links_with_labels(no_comments)
    tokenized, placeholders = replace_code_spans_with_tokens(no_links, prefix="CODE")
    cleaned = LIST_PREFIX_RE.sub("", tokenized)
    cleaned = cleaned.replace("**", "").replace("__", "")
    return cleaned.strip(), tuple(placeholders)


def split_markdown_table_row(line: str) -> list[str]:
    """Split a Markdown table row without splitting inside exact code spans or escaped pipes."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    n = len(stripped)
    i = 0
    while i < n:
        ch = stripped[i]
        if ch == "\\" and i + 1 < n:
            if stripped[i + 1] == "|":
                buf.append("|")
            else:
                buf.append(stripped[i : i + 2])
            i += 2
            continue
        if ch == "`":
            end = find_code_span_end(stripped, i)
            if end != -1:
                buf.append(stripped[i:end])
                i = end
                continue
            run_end = i
            while run_end < n and stripped[run_end] == "`":
                run_end += 1
            buf.append(stripped[i:run_end])
            i = run_end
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


# ---------------------------------------------------------------------------
# Primitive 2: YAML scalar-type-aware parser (plain vs quoted vs block)
# ---------------------------------------------------------------------------


def strip_unquoted_yaml_comment(value: str) -> str:
    """Strip an unquoted '# ...' comment from a plain YAML scalar line without misreading apostrophes."""
    n = len(value)
    for i, ch in enumerate(value):
        if ch == "#" and (i == 0 or value[i - 1].isspace()):
            return value[:i].rstrip()
    return value.rstrip()


def _parse_quoted_yaml_scalar(
    first_val: str,
    lines: list[str],
    next_idx: int,
    end_idx: int,
) -> tuple[str, int]:
    """Parse a single- or multi-line quoted YAML scalar; stop at the closing quote (ignoring trailing comments)."""
    quote = first_val[0]
    buf: list[str] = []
    cur = first_val[1:]
    idx = next_idx

    while True:
        i = 0
        n = len(cur)
        closed = False
        while i < n:
            ch = cur[i]
            if quote == '"' and ch == "\\" and i + 1 < n:
                nxt = cur[i + 1]
                if nxt == "n":
                    buf.append("\n")
                elif nxt == "t":
                    buf.append("\t")
                elif nxt == "r":
                    buf.append("\r")
                else:
                    buf.append(nxt)
                i += 2
                continue
            if quote == "'" and ch == "'" and i + 1 < n and cur[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            if ch == quote:
                closed = True
                break
            buf.append(ch)
            i += 1
        if closed or idx >= end_idx:
            break
        buf.append(" ")
        cur = lines[idx].strip()
        idx += 1

    return "".join(buf), idx


def _is_yaml_mapping_or_seq_line(line: str) -> bool:
    stripped = line.lstrip()
    return bool(re.match(r"^[A-Za-z0-9_-]+:\s*(?:$|\s)", stripped)) or stripped.startswith("- ")


def parse_yaml_kv_lines(
    lines: list[str],
    start_idx: int,
    end_idx: int,
    respect_ignore_comments: bool = False,
) -> list[tuple[str, int, str, int]]:
    """Return list of (key, start_line, value, indent) for YAML key-value pairs."""
    fields: list[tuple[str, int, str, int]] = []
    ignored = False
    ignore_next_line = -1
    i = start_idx
    while i < end_idx:
        line = lines[i]
        lineno = i + 1
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("#"):
            if respect_ignore_comments:
                for directive in DIRECTIVE_TOKEN_RE.findall(stripped[1:]):
                    if directive == "ignore-start":
                        ignored = True
                    elif directive == "ignore-end":
                        ignored = False
                    elif directive == "ignore-next-line":
                        ignore_next_line = lineno + 1
            i += 1
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_-]+):(?:\s+(.*))?$", line)
        if not match:
            i += 1
            continue
        indent = len(match.group(1))
        key = match.group(2)
        raw_rest = (match.group(3) or "").strip()
        start_line = lineno
        is_ignored_field = respect_ignore_comments and (ignored or start_line == ignore_next_line)

        # Case 1: Block scalar (>, |, >-, |-, >+, |+, >2, >2-, |2+, > # comment)
        if raw_rest and BLOCK_SCALAR_RE.match(raw_rest):
            block: list[str] = []
            i += 1
            while i < end_idx:
                cur = lines[i]
                if not cur.strip():
                    i += 1
                    continue
                cur_indent = len(cur) - len(cur.lstrip())
                if cur_indent <= indent:
                    break
                block.append(cur.strip())
                i += 1
            if not is_ignored_field:
                fields.append((key, start_line, " ".join(block), indent))
            continue

        # Case 2: Empty or comment-only rest -> look for indented scalar on next line(s)
        if not raw_rest or raw_rest.startswith("#"):
            j = i + 1
            while j < end_idx and (not lines[j].strip() or lines[j].lstrip().startswith("#")):
                j += 1
            if j < end_idx:
                next_indent = len(lines[j]) - len(lines[j].lstrip())
                next_stripped = lines[j].strip()
                if next_indent > indent and not _is_yaml_mapping_or_seq_line(lines[j]):
                    if next_stripped[0] in ('"', "'"):
                        val, new_i = _parse_quoted_yaml_scalar(next_stripped, lines, j + 1, end_idx)
                        if not is_ignored_field:
                            fields.append((key, start_line, val, indent))
                        i = new_i
                        continue
                    plain_parts = [strip_unquoted_yaml_comment(next_stripped)]
                    k = j + 1
                    while k < end_idx:
                        cur = lines[k]
                        if not cur.strip():
                            k += 1
                            continue
                        if cur.lstrip().startswith("#"):
                            break
                        cur_indent = len(cur) - len(cur.lstrip())
                        if cur_indent <= indent or _is_yaml_mapping_or_seq_line(cur):
                            break
                        plain_parts.append(strip_unquoted_yaml_comment(cur.strip()))
                        k += 1
                    if not is_ignored_field:
                        fields.append((key, start_line, " ".join(p for p in plain_parts if p), indent))
                    i = k
                    continue
            i += 1
            continue

        # Case 3: Quoted scalar (single-line or multi-line, trailing # comments ignored)
        if raw_rest[0] in ('"', "'"):
            val, new_i = _parse_quoted_yaml_scalar(raw_rest, lines, i + 1, end_idx)
            if not is_ignored_field:
                fields.append((key, start_line, val, indent))
            i = new_i
            continue

        # Case 4: Unquoted plain scalar (with optional indented continuation lines)
        plain_parts = [strip_unquoted_yaml_comment(raw_rest)]
        k = i + 1
        while k < end_idx:
            cur = lines[k]
            if not cur.strip():
                k += 1
                continue
            if cur.lstrip().startswith("#"):
                break
            cur_indent = len(cur) - len(cur.lstrip())
            if cur_indent <= indent or _is_yaml_mapping_or_seq_line(cur):
                break
            plain_parts.append(strip_unquoted_yaml_comment(cur.strip()))
            k += 1
        if not is_ignored_field:
            fields.append((key, start_line, " ".join(p for p in plain_parts if p), indent))
        i = k

    return fields


def parse_frontmatter_fields(lines: list[str]) -> tuple[int, list[tuple[str, int, str]]]:
    """Return (body_start_index, [(key, start_line, value), ...])."""
    if not lines or lines[0].strip() != "---":
        return 0, []
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return 0, []
    parsed = parse_yaml_kv_lines(lines, 1, end_idx, respect_ignore_comments=True)
    return end_idx + 1, [(k, ln, val) for k, ln, val, _indent in parsed]


def extract_yaml_segments(source: str, surface: str) -> list[Segment]:
    lines = source.splitlines()
    parsed = parse_yaml_kv_lines(lines, 0, len(lines), respect_ignore_comments=True)
    segments: list[Segment] = []
    for key, lineno, val, _indent in parsed:
        if key in {"display_name", "short_description", "default_prompt", "description", "summary"} and val.strip():
            cleaned, placeholders = scrub_markdown_prose(val)
            segments.append(
                Segment(
                    location=f"{key}:L{lineno}",
                    line=lineno,
                    surface=surface,
                    text=cleaned,
                    raw_text=val,
                    placeholders=placeholders,
                )
            )
    return segments


# ---------------------------------------------------------------------------
# Markdown document extraction and relative-link checking
# ---------------------------------------------------------------------------


def check_line_links(
    path: Path,
    skill_root: Path | None,
    line_no_comments: str,
    lineno: int,
    surface: str,
    file_label: str,
    raw_line: str,
) -> list[Finding]:
    findings: list[Finding] = []
    for _start, _end, _label, raw_target in iter_markdown_links(line_no_comments, recursive=True):
        if not raw_target:
            continue
        if raw_target.startswith("#") or URI_SCHEME_RE.match(raw_target):
            continue
        path_part = raw_target.split("#", 1)[0].split("?", 1)[0]
        if not path_part:
            continue
        decoded = urllib.parse.unquote(path_part)
        if os.path.isabs(decoded):
            findings.append(
                Finding(
                    file=file_label,
                    line=lineno,
                    location=f"L{lineno}",
                    surface=surface,
                    rule_id="broken-relative-link",
                    rule_name=f"Markdown link uses an absolute host path instead of a relative path: {raw_target}",
                    text=raw_line.strip(),
                )
            )
            continue
        try:
            resolved = (path.parent / decoded).resolve()
        except OSError:
            findings.append(
                Finding(
                    file=file_label,
                    line=lineno,
                    location=f"L{lineno}",
                    surface=surface,
                    rule_id="broken-relative-link",
                    rule_name=f"relative Markdown link could not be resolved: {raw_target}",
                    text=raw_line.strip(),
                )
            )
            continue
        if skill_root is not None:
            try:
                resolved.relative_to(skill_root)
            except ValueError:
                findings.append(
                    Finding(
                        file=file_label,
                        line=lineno,
                        location=f"L{lineno}",
                        surface=surface,
                        rule_id="broken-relative-link",
                        rule_name=f"relative Markdown link escapes the skill root: {raw_target}",
                        text=raw_line.strip(),
                    )
                )
                continue
        if not resolved.exists():
            findings.append(
                Finding(
                    file=file_label,
                    line=lineno,
                    location=f"L{lineno}",
                    surface=surface,
                    rule_id="broken-relative-link",
                    rule_name=f"relative Markdown link target does not exist: {raw_target}",
                    text=raw_line.strip(),
                )
            )
    return findings


def extract_markdown_segments(
    path: Path,
    source: str,
    exclude_sections: list[str],
    check_links: bool,
    file_label: str,
    skill_root: Path | None = None,
) -> tuple[list[Segment], list[Finding]]:
    lines = source.splitlines()
    segments: list[Segment] = []
    extra_findings: list[Finding] = []
    body_start, fm_fields = parse_frontmatter_fields(lines)

    for key, line_no, value in fm_fields:
        if key in {"description", "argument-hint"} and value.strip():
            cleaned_fm, fm_placeholders = scrub_markdown_prose(value)
            segments.append(
                Segment(
                    location=f"frontmatter.{key}",
                    line=line_no,
                    surface="discovery",
                    text=cleaned_fm,
                    raw_text=value,
                    placeholders=fm_placeholders,
                )
            )
            if key == "description" and len(value) > MAX_DESCRIPTION_CHARS:
                extra_findings.append(
                    Finding(
                        file=file_label,
                        line=line_no,
                        location="frontmatter.description",
                        surface="discovery",
                        rule_id="description-length",
                        rule_name=f"description length {len(value)} exceeds {MAX_DESCRIPTION_CHARS} chars",
                        text=value,
                    )
                )

    excluded_lower = [s.strip().lower() for s in exclude_sections if s.strip()]
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_html_comment = False
    ignored = False
    ignore_next_line = -1
    excluded_level: int | None = None
    in_when_to_use = False
    when_to_use_level: int | None = None
    surface_override: str | None = None

    for idx in range(body_start, len(lines)):
        lineno = idx + 1
        line = lines[idx]

        if not in_html_comment:
            if not in_fence:
                open_match = FENCE_OPEN_RE.match(line)
                if open_match:
                    marker = open_match.group(1)
                    info = open_match.group(2)
                    if not (marker[0] == "`" and "`" in info):
                        in_fence = True
                        fence_char = marker[0]
                        fence_len = len(marker)
                        continue
            else:
                close_match = FENCE_CLOSE_RE.match(line)
                if close_match:
                    marker = close_match.group(1)
                    if marker[0] == fence_char and len(marker) >= fence_len:
                        in_fence = False
                        continue
                continue

        directives, visible_line, in_html_comment = extract_markdown_comment_directives(line, in_html_comment)
        for directive in directives:
            if directive == "ignore-start":
                ignored = True
            elif directive == "ignore-end":
                ignored = False
            elif directive == "ignore-next-line":
                ignore_next_line = lineno + 1
            elif directive.startswith("surface="):
                val = directive.split("=", 1)[1]
                surface_override = None if val == "reset" else val

        if not visible_line.strip():
            continue

        heading_match = HEADING_RE.match(visible_line)
        if heading_match:
            level = len(heading_match.group(1))
            raw_title = heading_match.group(2).strip()
            cleaned_heading, heading_placeholders = scrub_markdown_prose(raw_title)
            title_lower = cleaned_heading.lower()
            if excluded_level is not None and level <= excluded_level:
                excluded_level = None
            if excluded_level is None and any(pat in title_lower for pat in excluded_lower):
                excluded_level = level
            if when_to_use_level is not None and level <= when_to_use_level:
                in_when_to_use = False
                when_to_use_level = None
            if path.name == "SKILL.md" and title_lower == "when to use":
                in_when_to_use = True
                when_to_use_level = level

            if ignored or lineno == ignore_next_line or excluded_level is not None:
                continue
            surface = surface_override or ("discovery" if in_when_to_use else "instruction")
            if check_links:
                extra_findings.extend(
                    check_line_links(path, skill_root, visible_line, lineno, surface, file_label, line)
                )
            if cleaned_heading:
                segments.append(
                    Segment(
                        location=f"L{lineno}",
                        line=lineno,
                        surface=surface,
                        text=cleaned_heading,
                        raw_text=raw_title,
                        placeholders=heading_placeholders,
                    )
                )
            continue

        if ignored or lineno == ignore_next_line or excluded_level is not None:
            continue

        surface = surface_override or ("discovery" if in_when_to_use else "instruction")
        if check_links:
            extra_findings.extend(
                check_line_links(path, skill_root, visible_line, lineno, surface, file_label, line)
            )

        if TABLE_SEP_RE.match(visible_line):
            continue

        stripped = visible_line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            cells = split_markdown_table_row(stripped)
            for col_idx, cell in enumerate(cells, start=1):
                cleaned_cell, cell_placeholders = scrub_markdown_prose(cell)
                if cleaned_cell:
                    segments.append(
                        Segment(
                            location=f"L{lineno}:col{col_idx}",
                            line=lineno,
                            surface=surface,
                            text=cleaned_cell,
                            raw_text=cell,
                            placeholders=cell_placeholders,
                        )
                    )
            continue

        cleaned, line_placeholders = scrub_markdown_prose(visible_line)
        if cleaned:
            segments.append(
                Segment(
                    location=f"L{lineno}",
                    line=lineno,
                    surface=surface,
                    text=cleaned,
                    raw_text=stripped,
                    placeholders=line_placeholders,
                )
            )

    return segments, extra_findings


# ---------------------------------------------------------------------------
# Primitive 3: Python extractor (AST first, then tokenize, receiver-aware re)
# ---------------------------------------------------------------------------


def _collect_ignored_lines_from_python_tokens(source: str) -> set[int]:
    ignored_lines: set[int] = set()
    ignored = False
    last_line = len(source.splitlines())
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        ranges: list[tuple[int, int]] = []
        start_line: int | None = None
        for tok in tokens:
            if tok.type != tokenize.COMMENT:
                continue
            lineno = tok.start[0]
            for directive in DIRECTIVE_TOKEN_RE.findall(tok.string):
                if directive == "ignore-start":
                    if start_line is None:
                        start_line = lineno
                    ignored = True
                elif directive == "ignore-end":
                    if start_line is not None:
                        ranges.append((start_line, lineno))
                        start_line = None
                    ignored = False
                elif directive == "ignore-next-line":
                    ignored_lines.add(lineno + 1)
        if ignored and start_line is not None:
            ranges.append((start_line, last_line))
        for s_ln, e_ln in ranges:
            for ln in range(s_ln, e_ln + 1):
                ignored_lines.add(ln)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return ignored_lines


def _python_docstring_nodes(tree: ast.AST) -> set[int]:
    doc_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                doc_ids.add(id(node.body[0].value))
    return doc_ids


def _python_regex_arg_nodes(tree: ast.AST) -> set[int]:
    """Mark regex pattern arguments only on actual re/regex module calls, never compiled Pattern.sub() or client.search()."""
    re_funcs = {"compile", "match", "search", "sub", "subn", "findall", "finditer", "split", "fullmatch"}
    re_module_names: set[str] = {"re", "regex"}
    re_direct_funcs: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {"re", "regex"}:
                    re_module_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module in {"re", "regex"}:
                for alias in node.names:
                    if alias.name in re_funcs:
                        re_direct_funcs.add(alias.asname or alias.name)

    regex_ids: set[int] = set()

    def _mark_subtree(target: ast.AST) -> None:
        for child in ast.walk(target):
            regex_ids.add(id(child))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        is_re_call = False
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in re_module_names
            and node.func.attr in re_funcs
        ):
            is_re_call = True
        elif isinstance(node.func, ast.Name) and node.func.id in re_direct_funcs:
            is_re_call = True
        if not is_re_call:
            continue
        if node.args:
            _mark_subtree(node.args[0])
        for kw in node.keywords:
            if kw.arg == "pattern":
                _mark_subtree(kw.value)
    return regex_ids


class _PythonStringCollector(ast.NodeVisitor):
    def __init__(self, skip_ids: set[int], ignored_lines: set[int]) -> None:
        self.skip_ids = skip_ids
        self.ignored_lines = ignored_lines
        self.items: list[tuple[int, int, Segment]] = []

    def visit_FormattedValue(self, node: ast.FormattedValue) -> None:
        self.visit(node.value)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        if id(node) in self.skip_ids:
            return
        lineno = getattr(node, "lineno", 1)
        col = getattr(node, "col_offset", 0)
        parts: list[str] = []
        raw_parts: list[str] = []
        placeholders: list[tuple[str, str]] = []
        var_idx = 0
        for child in node.values:
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                parts.append(child.value)
                raw_parts.append(child.value)
            else:
                token = f"VAR{var_idx}"
                var_idx += 1
                parts.append(token)
                raw_parts.append("{...}")
                placeholders.append((token, "{...}"))
                self.visit(child)
        if lineno in self.ignored_lines:
            return
        val = "".join(parts).strip()
        raw_val = "".join(raw_parts).strip()
        if val and has_prose_structure(val):
            self.items.append(
                (
                    lineno,
                    col,
                    Segment(
                        location=f"L{lineno}",
                        line=lineno,
                        surface="user-facing",
                        text=val,
                        raw_text=raw_val,
                        placeholders=tuple(placeholders),
                    ),
                )
            )

    def visit_Constant(self, node: ast.Constant) -> None:
        if not isinstance(node.value, str) or id(node) in self.skip_ids:
            return
        lineno = getattr(node, "lineno", 1)
        col = getattr(node, "col_offset", 0)
        if lineno in self.ignored_lines:
            return
        val = node.value.strip()
        if val and has_prose_structure(val):
            self.items.append(
                (
                    lineno,
                    col,
                    Segment(
                        location=f"L{lineno}",
                        line=lineno,
                        surface="user-facing",
                        text=val,
                        raw_text=val,
                    ),
                )
            )


def extract_python_user_facing_segments(source: str, file_label: str) -> list[Segment]:
    """Parse Python AST first (failing explicitly on syntax/indentation errors), then extract user-facing strings."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"{file_label}:{exc.lineno or 1}: Python syntax error: {exc.msg}") from exc

    ignored_lines = _collect_ignored_lines_from_python_tokens(source)
    skip_ids = _python_docstring_nodes(tree) | _python_regex_arg_nodes(tree)
    collector = _PythonStringCollector(skip_ids=skip_ids, ignored_lines=ignored_lines)
    collector.visit(tree)
    collector.items.sort(key=lambda item: (item[0], item[1]))
    return [seg for _ln, _col, seg in collector.items]


# ---------------------------------------------------------------------------
# Primitive 4: Unified Shell single-pass line lexer + heredoc queue state machine
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ShellCommandChunk:
    skeleton: str
    quoted_strings: list[tuple[str, str]]  # (quote_char, text)
    heredocs: list[tuple[str, bool]]  # (delimiter, strip_tabs)


@dataclass(frozen=True)
class _LexedShellLine:
    commands: list[_ShellCommandChunk]
    comment_text: str


def _decode_printf_escapes(text: str) -> str:
    """Decode \\n, \\r, \\t inside single-quoted printf strings so sentence/word boundaries stay intact."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt in ("n", "r"):
                out.append("\n")
                i += 2
                continue
            if nxt == "t":
                out.append(" ")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


def lex_shell_line(raw_line: str) -> _LexedShellLine:
    """Lex one shell line into per-command chunks (respecting arithmetic blocks, escapes, quotes, and heredocs)."""
    commands: list[_ShellCommandChunk] = []
    cur_skeleton: list[str] = []
    cur_quoted: list[tuple[str, str]] = []
    cur_heredocs: list[tuple[str, bool]] = []
    comment_text = ""

    def _flush_cmd() -> None:
        nonlocal cur_skeleton, cur_quoted, cur_heredocs
        skel = "".join(cur_skeleton)
        if skel.strip() or cur_quoted or cur_heredocs:
            commands.append(_ShellCommandChunk(skel, cur_quoted, cur_heredocs))
        cur_skeleton = []
        cur_quoted = []
        cur_heredocs = []

    n = len(raw_line)
    i = 0
    arith_paren_stack: list[int] = []
    while i < n:
        ch = raw_line[i]
        # Track arithmetic contexts $(( ... )) and (( ... )) with inner grouping-paren depth
        # so nested '))' does not close arithmetic early and '<<' bit-shifts never trigger heredocs.
        if arith_paren_stack:
            if raw_line.startswith("$((", i):
                arith_paren_stack.append(0)
                cur_skeleton.append("$((")
                i += 3
                continue
            if ch == "(":
                arith_paren_stack[-1] += 1
                cur_skeleton.append("(")
                i += 1
                continue
            if arith_paren_stack[-1] == 0 and raw_line.startswith("))", i):
                arith_paren_stack.pop()
                cur_skeleton.append("))")
                i += 2
                continue
            if ch == ")" and arith_paren_stack[-1] > 0:
                arith_paren_stack[-1] -= 1
                cur_skeleton.append(")")
                i += 1
                continue
            cur_skeleton.append(ch)
            i += 1
            continue
        if raw_line.startswith("$((", i):
            arith_paren_stack.append(0)
            cur_skeleton.append("$((")
            i += 3
            continue
        if raw_line.startswith("((", i):
            arith_paren_stack.append(0)
            cur_skeleton.append("((")
            i += 2
            continue
        # Unquoted backslash escape
        if ch == "\\" and i + 1 < n:
            cur_skeleton.append(" ")
            i += 2
            continue
        # Comment starts at '#' when unquoted and at start or preceded by whitespace
        if ch == "#" and (i == 0 or raw_line[i - 1].isspace()):
            comment_text = raw_line[i + 1 :]
            break
        # Command separators split per-command chunks (&&, ||, ;, |)
        if raw_line.startswith("&&", i) or raw_line.startswith("||", i):
            _flush_cmd()
            i += 2
            continue
        if ch in (";", "|"):
            _flush_cmd()
            i += 1
            continue
        # Heredoc operator '<<' or '<<-' (not '<<<' here-string)
        if ch == "<" and i + 1 < n and raw_line[i + 1] == "<":
            if i + 2 < n and raw_line[i + 2] == "<":
                cur_skeleton.append("<<<")
                i += 3
                continue
            j = i + 2
            strip_tabs = False
            if j < n and raw_line[j] == "-":
                strip_tabs = True
                j += 1
            while j < n and raw_line[j] in (" ", "\t"):
                j += 1
            delim_buf: list[str] = []
            while j < n and not raw_line[j].isspace() and raw_line[j] not in (";", "&", "|", ")", ">", "<"):
                c = raw_line[j]
                if c == "\\" and j + 1 < n:
                    delim_buf.append(raw_line[j + 1])
                    j += 2
                elif c == "'":
                    end = raw_line.find("'", j + 1)
                    if end == -1:
                        break
                    delim_buf.append(raw_line[j + 1 : end])
                    j = end + 1
                elif c == '"':
                    end = raw_line.find('"', j + 1)
                    if end == -1:
                        break
                    delim_buf.append(raw_line[j + 1 : end])
                    j = end + 1
                else:
                    delim_buf.append(c)
                    j += 1
            delim = "".join(delim_buf)
            if delim:
                cur_heredocs.append((delim, strip_tabs))
                cur_skeleton.append(" ")
                i = j
                continue
        # Single-quoted string
        if ch == "'":
            end = raw_line.find("'", i + 1)
            if end == -1:
                break
            cur_quoted.append(("'", raw_line[i + 1 : end]))
            cur_skeleton.append(" ")
            i = end + 1
            continue
        # Double-quoted string (preserve word/sentence breaks on \n, \r, \t)
        if ch == '"':
            buf: list[str] = []
            i += 1
            while i < n and raw_line[i] != '"':
                if raw_line[i] == "\\" and i + 1 < n:
                    nxt = raw_line[i + 1]
                    if nxt in ("n", "r"):
                        buf.append("\n")
                    elif nxt == "t":
                        buf.append(" ")
                    elif nxt in ('"', "\\", "$", "`"):
                        buf.append(nxt)
                    else:
                        buf.append("\\")
                        buf.append(nxt)
                    i += 2
                else:
                    buf.append(raw_line[i])
                    i += 1
            cur_quoted.append(('"', "".join(buf)))
            cur_skeleton.append(" ")
            if i < n and raw_line[i] == '"':
                i += 1
            continue
        cur_skeleton.append(ch)
        i += 1

    _flush_cmd()
    return _LexedShellLine(commands=commands, comment_text=comment_text)


def _replace_shell_vars(text: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    idx = 0
    placeholders: list[tuple[str, str]] = []

    def _sub(match: re.Match[str]) -> str:
        nonlocal idx
        tok = f"VAR{idx}"
        idx += 1
        placeholders.append((tok, match.group(0)))
        return tok

    replaced = SHELL_VAR_RE.sub(_sub, text)
    return replaced, tuple(placeholders)


def extract_shell_user_facing_segments(source: str) -> list[Segment]:
    """Extract user-facing prose from echo/printf/fail/die commands and per-command cat heredocs."""
    segments: list[Segment] = []
    emit_re = re.compile(r"\b(echo|printf|fail|die|warn|error)\b")
    printf_re = re.compile(r"\bprintf\b")
    cat_re = re.compile(r"\bcat\b")
    ignored = False
    ignore_next_line = -1
    heredoc_queue: list[tuple[str, bool, bool]] = []

    for lineno, raw_line in enumerate(source.splitlines(), start=1):
        if heredoc_queue:
            delim, strip_tabs, should_scan = heredoc_queue[0]
            candidate = raw_line.lstrip("\t") if strip_tabs else raw_line
            if candidate == delim:
                heredoc_queue.pop(0)
                continue
            if should_scan and not ignored and lineno != ignore_next_line:
                stripped = raw_line.strip()
                if stripped and has_prose_structure(stripped):
                    text, placeholders = _replace_shell_vars(stripped)
                    segments.append(
                        Segment(
                            location=f"L{lineno}",
                            line=lineno,
                            surface="user-facing",
                            text=text,
                            raw_text=stripped,
                            placeholders=placeholders,
                        )
                    )
            continue

        lexed = lex_shell_line(raw_line)
        if lexed.comment_text:
            for directive in DIRECTIVE_TOKEN_RE.findall(lexed.comment_text):
                if directive == "ignore-start":
                    ignored = True
                elif directive == "ignore-end":
                    ignored = False
                elif directive == "ignore-next-line":
                    ignore_next_line = lineno + 1

        line_ignored = ignored or lineno == ignore_next_line
        for cmd in lexed.commands:
            if cmd.heredocs:
                is_cat_cmd = bool(cat_re.search(cmd.skeleton))
                for delim, strip_tabs in cmd.heredocs:
                    heredoc_queue.append((delim, strip_tabs, is_cat_cmd and not line_ignored))

        if line_ignored:
            continue

        for cmd in lexed.commands:
            if not emit_re.search(cmd.skeleton):
                continue
            is_printf = bool(printf_re.search(cmd.skeleton))
            for quote_char, raw_val in cmd.quoted_strings:
                val = _decode_printf_escapes(raw_val) if (quote_char == "'" and is_printf) else raw_val
                val_stripped = val.strip()
                if not val_stripped or not has_prose_structure(val_stripped):
                    continue
                text, placeholders = _replace_shell_vars(val_stripped)
                segments.append(
                    Segment(
                        location=f"L{lineno}",
                        line=lineno,
                        surface="user-facing",
                        text=text,
                        raw_text=val_stripped,
                        placeholders=placeholders,
                    )
                )
    return segments


# ---------------------------------------------------------------------------
# JSON extraction
# ---------------------------------------------------------------------------


def _reject_non_finite(value: str) -> None:
    raise ValueError(f"non-finite JSON constant: {value}")


def extract_json_segments(source: str, surface: str, file_label: str) -> list[Segment]:
    try:
        data = json.loads(source, parse_constant=_reject_non_finite)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"{file_label}: invalid JSON: {exc}") from exc
    segments: list[Segment] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                walk(v, f"{path}[{idx}]")
        elif isinstance(node, str) and node.strip():
            segments.append(
                Segment(
                    location=path or "$",
                    line=1,
                    surface=surface,
                    text=node.strip(),
                    raw_text=node,
                )
            )

    walk(data, "")
    return segments


# ---------------------------------------------------------------------------
# Primitive 5: Fail-fast config validation + upfront rule compilation
# ---------------------------------------------------------------------------


def _reject_unknown_keys(obj: dict[str, Any], allowed: set[str], context: str) -> None:
    unknown = sorted(set(obj.keys()) - allowed)
    if unknown:
        joined = ", ".join(unknown)
        label = "unknown key" if len(unknown) == 1 else "unknown keys"
        raise ValueError(f"{context}: {label}: {joined}.")


def _require_str_list(obj: dict[str, Any], field: str, context: str) -> list[str]:
    val = obj.get(field)
    if val is None:
        return []
    if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
        raise ValueError(f"{context}.{field} must be an array of strings.")
    return list(val)


def _require_positive_int_or_none(val: Any, field_name: str) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise ValueError(f"{field_name} must be a positive integer.")
    return val


def _is_token_char(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch in ("_", "-")


def _compile_rule_dict(rule: dict[str, Any], context: str) -> CompiledRule:
    try:
        regex = re.compile(str(rule["pattern"]), compile_flags(str(rule.get("flags", ""))))
    except re.error as exc:
        raise ValueError(f"{context}: invalid regex in rule '{rule['id']}': {exc}") from exc
    return CompiledRule(
        rule_id=str(rule["id"]),
        rule_name=str(rule["name"]),
        regex=regex,
        prose_only=bool(rule.get("prose_only", False)),
        surfaces=frozenset(rule.get("surfaces", ALL_SURFACES)),
    )


def validate_config(cfg: Any) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        raise ValueError("Config file must contain a JSON object.")
    _reject_unknown_keys(cfg, ALLOWED_CONFIG_KEYS, "config")

    validated: dict[str, Any] = {}
    for list_field in ("allow", "disableRules", "excludeSections", "excludePaths"):
        validated[list_field] = _require_str_list(cfg, list_field, "config")

    validated["maxWords"] = _require_positive_int_or_none(cfg.get("maxWords"), "config.maxWords")
    validated["userFacingMaxWords"] = _require_positive_int_or_none(
        cfg.get("userFacingMaxWords"), "config.userFacingMaxWords"
    )

    raw_extra = cfg.get("extraRules")
    extra_rules: list[dict[str, Any]] = []
    if raw_extra is not None:
        if not isinstance(raw_extra, list):
            raise ValueError("config.extraRules must be an array of rule objects.")
        for idx, item in enumerate(raw_extra):
            ctx = f"config.extraRules[{idx}]"
            if not isinstance(item, dict):
                raise ValueError(f"{ctx} must be an object.")
            _reject_unknown_keys(item, ALLOWED_EXTRA_RULE_KEYS, ctx)
            for req in ("id", "name", "pattern"):
                v = item.get(req)
                if not isinstance(v, str) or not v.strip():
                    raise ValueError(f"{ctx}.{req} must be a non-empty string.")
            flags = item.get("flags", "")
            if not isinstance(flags, str) or any(ch not in "ims" for ch in flags):
                raise ValueError(f"{ctx}.flags must be a string containing only 'i', 'm', or 's'.")
            prose_only = item.get("prose_only", False)
            if not isinstance(prose_only, bool):
                raise ValueError(f"{ctx}.prose_only must be a boolean.")
            surfaces = item.get("surfaces")
            if surfaces is None:
                surfaces_list = list(ALL_SURFACES)
            else:
                surfaces_list = _require_str_list(item, "surfaces", ctx)
                invalid = [s for s in surfaces_list if s not in ALLOWED_SURFACE_SET]
                if not surfaces_list or invalid:
                    raise ValueError(
                        f"{ctx}.surfaces must be a non-empty subset of {list(ALL_SURFACES)}."
                    )
            rule_obj = {
                "id": item["id"],
                "name": item["name"],
                "pattern": item["pattern"],
                "flags": flags,
                "prose_only": prose_only,
                "surfaces": surfaces_list,
            }
            # Compile eagerly so invalid regexes fail even when 0 files are scanned.
            _compile_rule_dict(rule_obj, ctx)
            extra_rules.append(rule_obj)
    validated["extraRules"] = extra_rules

    raw_terms = cfg.get("terminology")
    terminology: list[dict[str, Any]] = []
    if raw_terms is not None:
        if not isinstance(raw_terms, list):
            raise ValueError("config.terminology must be an array of terminology objects.")
        for idx, entry in enumerate(raw_terms):
            ctx = f"config.terminology[{idx}]"
            if not isinstance(entry, dict):
                raise ValueError(f"{ctx} must be an object.")
            _reject_unknown_keys(entry, ALLOWED_TERMINOLOGY_KEYS, ctx)
            prefer = entry.get("prefer")
            if not isinstance(prefer, str) or not prefer.strip():
                raise ValueError(f"{ctx}.prefer must be a non-empty string.")
            avoid = _require_str_list(entry, "avoid", ctx)
            if not avoid or any(not a.strip() for a in avoid):
                raise ValueError(f"{ctx}.avoid must be a non-empty array of non-empty strings.")
            case_sensitive = entry.get("caseSensitive", False)
            if not isinstance(case_sensitive, bool):
                raise ValueError(f"{ctx}.caseSensitive must be a boolean.")
            surfaces = entry.get("surfaces")
            if surfaces is None:
                surfaces_list = list(ALL_SURFACES)
            else:
                surfaces_list = _require_str_list(entry, "surfaces", ctx)
                invalid = [s for s in surfaces_list if s not in ALLOWED_SURFACE_SET]
                if not surfaces_list or invalid:
                    raise ValueError(
                        f"{ctx}.surfaces must be a non-empty subset of {list(ALL_SURFACES)}."
                    )
            terminology.append(
                {
                    "prefer": prefer.strip(),
                    "avoid": [a.strip() for a in avoid],
                    "caseSensitive": case_sensitive,
                    "surfaces": surfaces_list,
                }
            )
    validated["terminology"] = terminology
    return validated


def build_terminology_rules(terminology: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for idx, entry in enumerate(terminology, start=1):
        prefer = entry["prefer"]
        case_sensitive = entry["caseSensitive"]
        surfaces = entry["surfaces"]
        for avoid in entry["avoid"]:
            escaped = re.escape(avoid)
            prefix = r"(?<![A-Za-z0-9_-])" if _is_token_char(avoid[0]) else ""
            suffix = r"(?![A-Za-z0-9_-])" if _is_token_char(avoid[-1]) else ""
            rules.append(
                {
                    "id": f"terminology-{idx}",
                    "name": f"inconsistent term '{avoid}' (use '{prefer}' for one word per concept)",
                    "pattern": f"{prefix}{escaped}{suffix}",
                    "flags": "" if case_sensitive else "i",
                    "surfaces": surfaces,
                }
            )
    return rules


def _restore_placeholders(text: str, placeholders: Iterable[tuple[str, str]]) -> str:
    mapping = {token: original for token, original in placeholders if token}
    if not mapping:
        return text
    pattern = re.compile("|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    return pattern.sub(lambda m: mapping[m.group(0)], text)


def check_segments(
    file_label: str,
    segments: Iterable[Segment],
    compiled_rules: list[CompiledRule],
    allow: list[str],
    max_words: int | None,
    user_facing_max_words: int | None,
) -> list[Finding]:
    findings: list[Finding] = []
    for seg in segments:
        if not is_prose_like(seg.text):
            continue
        cleaned = seg.text
        allow_map: list[tuple[str, str]] = []
        for allow_idx, phrase in enumerate(allow):
            if phrase and phrase in cleaned:
                token = f"ALLOW{allow_idx}"
                cleaned = cleaned.replace(phrase, token)
                allow_map.append((token, phrase))

        for rule in compiled_rules:
            if seg.surface not in rule.surfaces:
                continue
            if rule.prose_only and not has_prose_structure(cleaned):
                continue
            if rule.regex.search(cleaned):
                findings.append(
                    Finding(
                        file=file_label,
                        line=seg.line,
                        location=seg.location,
                        surface=seg.surface,
                        rule_id=rule.rule_id,
                        rule_name=rule.rule_name,
                        text=seg.raw_text.replace("\n", "\\n"),
                    )
                )

        word_limit = user_facing_max_words if seg.surface == "user-facing" else max_words
        if word_limit is not None and word_limit > 0:
            all_placeholders = [*allow_map, *seg.placeholders]
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", cleaned):
                words = WORD_RE.findall(sentence)
                if len(words) > word_limit:
                    readable = _restore_placeholders(sentence.strip(), all_placeholders)
                    findings.append(
                        Finding(
                            file=file_label,
                            line=seg.line,
                            location=seg.location,
                            surface=seg.surface,
                            rule_id="long-sentence",
                            rule_name=f"sentence has {len(words)} words (limit {word_limit})",
                            text=readable,
                        )
                    )
    return findings


def _strip_dot_slash(path_str: str) -> str:
    norm = path_str.strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def is_excluded_path(rel_posix: str, exclude_paths: list[str]) -> bool:
    norm = _strip_dot_slash(rel_posix)
    for pat in exclude_paths:
        clean = _strip_dot_slash(pat).rstrip("/")
        if not clean:
            continue
        if norm == clean or norm.startswith(clean + "/") or ("/" + clean + "/") in ("/" + norm + "/"):
            return True
    return False


def is_test_script(path: Path) -> bool:
    name = path.name.lower()
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith("-test.sh")
        or name == "test-all.sh"
    )


def discover_files(
    targets: list[str],
    include_scripts: bool,
    exclude_paths: list[str],
) -> list[tuple[Path, str, Path | None]]:
    """Return list of (path, label, skill_root_or_none) tuples to scan."""
    discovered: list[tuple[Path, str, Path | None]] = []
    seen: set[Path] = set()

    for target in targets:
        p = Path(target)
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {target}")
        if p.is_file():
            resolved = p.resolve()
            if resolved not in seen:
                seen.add(resolved)
                inferred_root = None
                for parent in [resolved.parent, *resolved.parents]:
                    if (parent / "SKILL.md").is_file():
                        inferred_root = parent
                        break
                discovered.append((p, p.as_posix(), inferred_root))
            continue

        root_resolved = p.resolve()
        for dirpath, dirs, files in os.walk(p):
            dirs[:] = sorted(
                d for d in dirs
                if d not in DEFAULT_EXCLUDED_DIRS and not d.startswith(".")
            )
            for name in sorted(files):
                fp = Path(dirpath) / name
                rel = fp.relative_to(p).as_posix()
                if is_excluded_path(rel, exclude_paths):
                    continue
                ext = fp.suffix.lower()
                include = False
                if ext == ".md":
                    include = True
                elif rel == "agents/openai.yaml" or (ext in {".yaml", ".yml"} and fp.parent.name == "agents"):
                    include = True
                elif include_scripts and rel.startswith("scripts/") and ext in {".py", ".sh"} and not is_test_script(fp):
                    include = True
                if not include:
                    continue
                try:
                    resolved = fp.resolve(strict=True)
                except OSError:
                    print(f"warning: skipping broken or unreadable symlink: {fp.as_posix()}", file=sys.stderr)
                    continue
                try:
                    resolved.relative_to(root_resolved)
                except ValueError:
                    print(f"warning: skipping symlink outside target root: {fp.as_posix()}", file=sys.stderr)
                    continue
                if resolved not in seen:
                    seen.add(resolved)
                    discovered.append((fp, fp.as_posix(), root_resolved))
    return discovered


def load_config(path: str | None) -> dict[str, Any]:
    if path is None:
        return {}
    if not path.strip():
        raise ValueError("Config file path must not be empty.")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle, parse_constant=_reject_non_finite)
    except FileNotFoundError as exc:
        raise ValueError(f"Config file not found: {path}") from exc
    except PermissionError as exc:
        raise ValueError(f"Cannot read config file: {path}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: config file is not valid UTF-8: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"Failed to read config file {path}: {exc.strerror or exc}") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: invalid config JSON: {exc}") from exc
    return validate_config(data)


def audit_targets(
    targets: list[str],
    config: dict[str, Any] | None = None,
    include_scripts: bool = False,
    max_words: int | None = None,
    user_facing_max_words: int | None = None,
    check_links: bool = True,
) -> tuple[list[Finding], int]:
    cfg = validate_config({} if config is None else config)
    max_words = _require_positive_int_or_none(max_words, "--max-words")
    user_facing_max_words = _require_positive_int_or_none(user_facing_max_words, "--user-facing-max-words")

    disabled = set(cfg["disableRules"])
    raw_rules = [r for r in DEFAULT_RULES if r["id"] not in disabled]
    raw_rules.extend(build_terminology_rules(cfg["terminology"]))
    raw_rules.extend(cfg["extraRules"])
    compiled_rules = [_compile_rule_dict(r, f"rule '{r['id']}'") for r in raw_rules]

    allow = cfg["allow"]
    exclude_sections = cfg["excludeSections"]
    exclude_paths = cfg["excludePaths"]
    eff_max_words = max_words if max_words is not None else cfg["maxWords"]
    eff_uf_max_words = (
        user_facing_max_words
        if user_facing_max_words is not None
        else (cfg["userFacingMaxWords"] if cfg["userFacingMaxWords"] is not None else eff_max_words)
    )

    files = discover_files(targets, include_scripts=include_scripts, exclude_paths=exclude_paths)
    all_findings: list[Finding] = []

    for fp, label, skill_root in files:
        try:
            source = fp.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"{label}: file is not valid UTF-8: {exc}") from exc
        except OSError as exc:
            raise ValueError(f"{label}: failed to read file: {exc.strerror or exc}") from exc

        ext = fp.suffix.lower()
        file_findings: list[Finding] = []
        if ext == ".md":
            segments, md_findings = extract_markdown_segments(
                fp,
                source,
                exclude_sections=exclude_sections,
                check_links=check_links,
                file_label=label,
                skill_root=skill_root,
            )
            file_findings.extend(md_findings)
        elif ext in {".yaml", ".yml"}:
            segments = extract_yaml_segments(source, surface="discovery")
        elif ext == ".py":
            segments = extract_python_user_facing_segments(source, file_label=label)
        elif ext == ".sh":
            segments = extract_shell_user_facing_segments(source)
        elif ext == ".json":
            segments = extract_json_segments(source, surface="user-facing", file_label=label)
        else:
            segments = [
                Segment(location=f"L{idx}", line=idx, surface="instruction", text=ln.strip(), raw_text=ln.strip())
                for idx, ln in enumerate(source.splitlines(), start=1)
                if ln.strip()
            ]

        file_findings.extend(
            check_segments(
                file_label=label,
                segments=segments,
                compiled_rules=compiled_rules,
                allow=allow,
                max_words=eff_max_words,
                user_facing_max_words=eff_uf_max_words,
            )
        )
        file_findings.sort(key=lambda f: (f.line, f.location, f.rule_id))
        all_findings.extend(file_findings)

    return all_findings, len(files)


def build_summary(findings: list[Finding], files_scanned: int) -> dict[str, Any]:
    by_surface = Counter(f.surface for f in findings)
    by_rule = Counter(f.rule_id for f in findings)
    return {
        "files_scanned": files_scanned,
        "finding_count": len(findings),
        "by_surface": dict(sorted(by_surface.items())),
        "by_rule": dict(sorted(by_rule.items())),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit Agent Skill wording, terminology, relative links, and user-facing script strings."
    )
    parser.add_argument("targets", nargs="+", help="Skill directories or files to audit.")
    parser.add_argument(
        "--config",
        help="Optional JSON config with terminology, extraRules, disableRules, allow, excludeSections, excludePaths, maxWords, userFacingMaxWords.",
    )
    parser.add_argument(
        "--include-scripts",
        action="store_true",
        help="Also scan user-facing prose strings in non-test scripts under scripts/.",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        default=None,
        help="Flag English instruction or discovery sentences exceeding N words.",
    )
    parser.add_argument(
        "--user-facing-max-words",
        type=int,
        default=None,
        help="Flag English user-facing sentences exceeding N words (defaults to --max-words).",
    )
    parser.add_argument(
        "--no-link-check",
        action="store_true",
        help="Skip relative Markdown link existence checks.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
        findings, files_scanned = audit_targets(
            args.targets,
            config=config,
            include_scripts=args.include_scripts,
            max_words=args.max_words,
            user_facing_max_words=args.user_facing_max_words,
            check_links=not args.no_link_check,
        )
    except (OSError, ValueError, json.JSONDecodeError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    summary = build_summary(findings, files_scanned)
    if args.format == "json":
        payload = {
            "summary": summary,
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f.file}:{f.location} [{f.surface}] [{f.rule_id}] {f.rule_name}")
            print(f"  {f.text}")
        if not findings:
            print(f"OK: {pluralize(files_scanned, 'file')} scanned, 0 findings.")
        else:
            print(f"\nFound {pluralize(len(findings), 'issue')} across {pluralize(files_scanned, 'file')}.")

    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
