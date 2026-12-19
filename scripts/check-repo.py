#!/usr/bin/env python3
"""Zero-dependency repository validation for all skills and docs.

Checks:
1. Every skills/<name>/SKILL.md has valid frontmatter (`name` == folder,
   non-empty `description` <= 1024 chars).
2. Every skill includes agents/openai.yaml with display_name, short_description,
   and default_prompt.
3. All relative Markdown links in README.md, skills/*/SKILL.md, and
   skills/*/references/*.md (outside fenced code blocks) resolve to existing files.
4. All Python files under scripts/ and skills/*/scripts/ compile cleanly.
5. All JSON files under skills/ parse as strict JSON (no NaN/Infinity).
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import sys
import tempfile
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"

FENCE_OPEN_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^\s*(?:>\s*)*(`{3,}|~{3,})\s*$")
URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing opening '---' on line 1")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError("missing closing '---' for frontmatter")

    data: dict[str, str] = {}
    i = 1
    while i < end_idx:
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not match:
            raise ValueError(f"malformed frontmatter line {i + 1}: {line!r}")
        key, raw_val = match.group(1), match.group(2).strip()
        if raw_val in (">", "|", ">-", "|-"):
            block: list[str] = []
            i += 1
            while i < end_idx and (lines[i].startswith("  ") or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            val = " ".join(part for part in block if part)
            data[key] = val
            continue
        if len(raw_val) >= 2 and raw_val[0] == raw_val[-1] and raw_val[0] in ('"', "'"):
            raw_val = raw_val[1:-1]
        data[key] = raw_val
        i += 1
    return data


def find_matching_backticks(text: str, start: int, count: int) -> int:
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


def scan_to_closing_paren(text: str, start: int) -> int:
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
        close_paren = scan_to_closing_paren(text, end_angle + 1)
        return (target, close_paren + 1) if close_paren != -1 else None
    depth = 1
    dest: list[str] = []
    while i < n and depth > 0:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            dest.append(text[i + 1])
            i += 2
            continue
        if ch == "(":
            depth += 1
            dest.append(ch)
            i += 1
            continue
        if ch == ")":
            depth -= 1
            if depth == 0:
                return "".join(dest).strip(), i + 1
            dest.append(ch)
            i += 1
            continue
        if ch.isspace():
            if depth != 1:
                return None
            close_paren = scan_to_closing_paren(text, i + 1)
            return ("".join(dest).strip(), close_paren + 1) if close_paren != -1 else None
        dest.append(ch)
        i += 1
    return None


def extract_inline_links(line: str) -> tuple[list[str], bool]:
    """Extract Markdown link/image targets outside code spans and HTML comments."""
    targets: list[str] = []
    opens_comment = False
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch == "`":
            ticks = 1
            while i + ticks < n and line[i + ticks] == "`":
                ticks += 1
            close = find_matching_backticks(line, i + ticks, ticks)
            i = (close + ticks) if close != -1 else (i + ticks)
            continue
        if line.startswith("<!--", i):
            end_c = line.find("-->", i + 4)
            if end_c == -1:
                opens_comment = True
                break
            i = end_c + 3
            continue
        if ch == "[" or (ch == "!" and i + 1 < n and line[i + 1] == "["):
            label_start = i + 2 if ch == "!" else i + 1
            j = label_start
            depth = 1
            while j < n and depth > 0:
                if line[j] == "`":
                    ticks = 1
                    while j + ticks < n and line[j + ticks] == "`":
                        ticks += 1
                    close = find_matching_backticks(line, j + ticks, ticks)
                    j = (close + ticks) if close != -1 else (j + ticks)
                    continue
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == "[":
                    depth += 1
                elif line[j] == "]":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if depth == 0 and j + 1 < n and line[j + 1] == "(":
                parsed = parse_link_destination(line, j + 1)
                if parsed is not None:
                    dest, after = parsed
                    nested, _ = extract_inline_links(line[label_start:j])
                    targets.extend(nested)
                    targets.append(dest)
                    i = after
                    continue
        i += 1
    return targets, opens_comment


def check_markdown_links(md_path: Path, errors: list[str]) -> None:
    text = md_path.read_text(encoding="utf-8")
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_comment = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if in_comment:
            end_c = line.find("-->")
            if end_c == -1:
                continue
            in_comment = False
            line = line[end_c + 3 :]
            if not line.strip():
                continue
        if not in_fence:
            m = FENCE_OPEN_RE.match(line)
            if m:
                marker, info = m.group(1), m.group(2)
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue
        else:
            m = FENCE_CLOSE_RE.match(line)
            if m and m.group(1)[0] == fence_char and len(m.group(1)) >= fence_len:
                in_fence = False
            continue

        targets, opens_comment = extract_inline_links(line)
        if opens_comment:
            in_comment = True
        for raw_target in targets:
            if not raw_target:
                continue
            if raw_target.startswith(("#", "//", "/")) or URI_SCHEME_RE.match(raw_target):
                continue
            path_part = raw_target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            decoded = urllib.parse.unquote(path_part)
            resolved = (md_path.parent / decoded).resolve()
            if not resolved.exists():
                rel = md_path.relative_to(REPO_ROOT).as_posix()
                errors.append(f"{rel}:{lineno}: broken relative link -> {raw_target}")


def check_openai_yaml(skill_dir: Path, errors: list[str]) -> None:
    yaml_path = skill_dir / "agents" / "openai.yaml"
    rel = yaml_path.relative_to(REPO_ROOT).as_posix()
    if not yaml_path.is_file():
        errors.append(f"{rel}: missing agents/openai.yaml")
        return
    content = yaml_path.read_text(encoding="utf-8")
    for field in ("display_name:", "short_description:", "default_prompt:"):
        if field not in content:
            errors.append(f"{rel}: missing required field '{field[:-1]}'")


def check_skills(errors: list[str]) -> None:
    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    if not skill_dirs:
        errors.append("skills/: no skill directories found")
        return

    for skill_dir in skill_dirs:
        skill_md = skill_dir / "SKILL.md"
        rel = skill_md.relative_to(REPO_ROOT).as_posix()
        if not skill_md.is_file():
            errors.append(f"{rel}: missing SKILL.md")
            continue
        try:
            fm = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{rel}: {exc}")
            continue

        name = fm.get("name", "")
        desc = fm.get("description", "")
        if name != skill_dir.name:
            errors.append(f"{rel}: frontmatter name {name!r} != directory {skill_dir.name!r}")
        if not desc:
            errors.append(f"{rel}: empty description")
        elif len(desc) > 1024:
            errors.append(f"{rel}: description length {len(desc)} exceeds 1024 chars")

        check_openai_yaml(skill_dir, errors)
        check_markdown_links(skill_md, errors)

        ref_dir = skill_dir / "references"
        if ref_dir.is_dir():
            for ref_md in sorted(ref_dir.glob("*.md")):
                check_markdown_links(ref_md, errors)


def check_python_syntax(errors: list[str]) -> None:
    py_files: list[Path] = []
    repo_scripts = REPO_ROOT / "scripts"
    if repo_scripts.is_dir():
        py_files.extend(sorted(repo_scripts.glob("*.py")))
    for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        sdir = skill_dir / "scripts"
        if sdir.is_dir():
            py_files.extend(sorted(sdir.glob("*.py")))

    with tempfile.TemporaryDirectory() as tmp:
        for py_file in py_files:
            cfile = os.path.join(tmp, f"{py_file.stem}.pyc")
            try:
                py_compile.compile(str(py_file), cfile=cfile, doraise=True)
            except py_compile.PyCompileError as exc:
                rel = py_file.relative_to(REPO_ROOT).as_posix()
                errors.append(f"{rel}: python syntax error: {exc.msg}")


def check_json_files(errors: list[str]) -> None:
    def reject_constant(val: str) -> None:
        raise ValueError(f"non-finite JSON constant: {val}")

    for json_file in sorted(SKILLS_DIR.rglob("*.json")):
        try:
            json.loads(json_file.read_text(encoding="utf-8"), parse_constant=reject_constant)
        except (ValueError, json.JSONDecodeError) as exc:
            rel = json_file.relative_to(REPO_ROOT).as_posix()
            errors.append(f"{rel}: invalid JSON: {exc}")


def main() -> int:
    errors: list[str] = []
    readme = REPO_ROOT / "README.md"
    if readme.is_file():
        check_markdown_links(readme, errors)
    check_skills(errors)
    check_python_syntax(errors)
    check_json_files(errors)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print(f"\nRepo check failed with {len(errors)} error(s).", file=sys.stderr)
        return 1

    skill_count = len([p for p in SKILLS_DIR.iterdir() if p.is_dir()])
    print(f"OK: {skill_count} skills, README links, Python syntax, and JSON files passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
