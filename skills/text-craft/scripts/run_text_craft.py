#!/usr/bin/env python3
"""Unified zero-dependency orchestrator for plain-wording and typography scanners.

Discovers companion scanners (plain-wording/scripts/scan_wording.py and
typography/scripts/scan_typography.py), routes explicit files by supported
extension, normalizes findings into a single P0/P1/P2 priority order, and
emits either a human-readable report or structured JSON.

Usage:
  python3 run_text_craft.py <file_or_dir> [...]
  python3 run_text_craft.py --include-doc-comments --strict-cjk-spacing src/ docs/
  python3 run_text_craft.py --wording-config plain-wording.json --typography-config typography.json src/
  python3 run_text_craft.py --only typography --format json styles/
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

WORDING_EXTS = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".py",
    ".json",
    ".swift",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".md",
    ".mdx",
    ".rst",
    ".txt",
}

TYPOGRAPHY_EXTS = {
    ".css",
    ".scss",
    ".pcss",
    ".postcss",
    ".html",
    ".htm",
    ".tsx",
    ".jsx",
    ".vue",
    ".svelte",
    ".astro",
    ".md",
    ".mdx",
}

WORDING_P0_RULES = {"broken-relative-link"}
WORDING_P1_RULES = {
    "modal-may",
    "jargon",
    "terminology",
    "vague-directive",
    "coined-phrase",
    "garden-path",
    "double-punctuation",
}

SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}
PHASE_ORDER = {"wording": 0, "typography": 1}


@dataclass(frozen=True)
class UnifiedFinding:
    file: str
    line: int
    severity: str
    phase: str
    surface: str
    rule_id: str
    message: str
    snippet: str


@dataclass(frozen=True)
class ScannerStatus:
    phase: str
    status: str
    scanner: str | None
    detail: str = ""


def classify_wording_severity(rule_id: str) -> str:
    if rule_id in WORDING_P0_RULES:
        return "P0"
    if rule_id in WORDING_P1_RULES or rule_id.startswith("terminology"):
        return "P1"
    return "P2"


def discover_companion_scanner(
    skill_name: str,
    script_name: str,
    explicit_path: str | None = None,
    search_roots: list[Path] | None = None,
) -> Path | None:
    """Locate a companion skill scanner by explicit override or standard skill roots."""
    if explicit_path:
        path = Path(explicit_path)
        if not path.is_file():
            raise FileNotFoundError(f"scanner not found: {explicit_path}")
        return path.resolve()

    if search_roots is not None:
        roots = search_roots
    else:
        lexical_parent = Path(os.path.abspath(__file__)).parent.parent.parent
        resolved_parent = Path(__file__).resolve().parent.parent.parent
        home = Path.home()
        codex_home = Path(os.environ.get("CODEX_HOME") or (home / ".codex"))
        roots = [
            lexical_parent,
            resolved_parent,
            home / ".agents" / "skills",
            codex_home / "skills",
            home / ".gemini" / "config" / "skills",
            home / ".claude" / "skills",
            home / ".cursor" / "skills",
        ]

    seen: set[Path] = set()
    for root in roots:
        candidate = root / skill_name / "scripts" / script_name
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.is_file():
            return resolved
    return None


def normalize_finding_path(raw_file: str, cwd: Path | None = None) -> str:
    """Normalize finding paths across scanners to cwd-relative POSIX when under cwd, else resolved POSIX."""
    if not raw_file:
        return ""
    base = (cwd or Path.cwd()).resolve()
    p = Path(raw_file)
    try:
        resolved = p.resolve()
    except OSError:
        return p.as_posix()
    try:
        return resolved.relative_to(base).as_posix()
    except ValueError:
        return resolved.as_posix()


def route_targets(targets: list[str]) -> tuple[list[str], list[str]]:
    """Partition and deduplicate targets into (wording_targets, typography_targets)."""
    wording_targets: list[str] = []
    typography_targets: list[str] = []

    validated: list[tuple[str, Path, bool]] = []
    dir_roots: list[Path] = []
    seen_dirs: set[Path] = set()

    for raw in targets:
        p = Path(raw)
        if not p.exists():
            raise FileNotFoundError(f"path not found: {raw}")
        resolved = p.resolve()
        is_dir = p.is_dir()
        if is_dir:
            if resolved in seen_dirs:
                continue
            seen_dirs.add(resolved)
            dir_roots.append(resolved)
        validated.append((raw, resolved, is_dir))

    seen_files: set[Path] = set()
    for raw, resolved, is_dir in validated:
        if is_dir:
            wording_targets.append(raw)
            typography_targets.append(raw)
            continue
        if resolved in seen_files:
            continue
        if any(resolved.is_relative_to(d) for d in dir_roots):
            continue
        seen_files.add(resolved)
        ext = resolved.suffix.lower()
        if ext in WORDING_EXTS:
            wording_targets.append(raw)
        if ext in TYPOGRAPHY_EXTS:
            typography_targets.append(raw)

    return wording_targets, typography_targets


def invoke_scanner_json(cmd: list[str], phase: str) -> Any:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 1):
        err = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"{phase} scanner failed: {err}")
    stdout = proc.stdout.strip()
    if not stdout:
        return [] if phase == "wording" else {"count": 0, "findings": []}
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{phase} scanner returned invalid JSON: {exc}") from exc


def normalize_wording_findings(raw_items: Any) -> list[UnifiedFinding]:
    if not isinstance(raw_items, list):
        raise RuntimeError("wording scanner JSON must be a list")
    findings: list[UnifiedFinding] = []
    for item in raw_items:
        rule_id = str(item.get("rule_id", "wording"))
        findings.append(
            UnifiedFinding(
                file=normalize_finding_path(str(item.get("file", ""))),
                line=int(item.get("line", 0)),
                severity=classify_wording_severity(rule_id),
                phase="wording",
                surface=str(item.get("surface", "ui")),
                rule_id=rule_id,
                message=str(item.get("rule_name", "")),
                snippet=str(item.get("text", "")).strip(),
            )
        )
    return findings


def normalize_typography_findings(raw_payload: Any) -> list[UnifiedFinding]:
    if isinstance(raw_payload, dict):
        raw_items = raw_payload.get("findings", [])
    elif isinstance(raw_payload, list):
        raw_items = raw_payload
    else:
        raise RuntimeError("typography scanner JSON must be an object or list")

    findings: list[UnifiedFinding] = []
    for item in raw_items:
        sev = str(item.get("severity", "P2"))
        if sev not in SEVERITY_ORDER:
            sev = "P2"
        findings.append(
            UnifiedFinding(
                file=normalize_finding_path(str(item.get("file", ""))),
                line=int(item.get("line", 0)),
                severity=sev,
                phase="typography",
                surface=str(item.get("surface", "ui")),
                rule_id=str(item.get("rule_id", "typography")),
                message=str(item.get("message", "")),
                snippet=str(item.get("snippet", "")).strip(),
            )
        )
    return findings


def deduplicate_and_sort(findings: list[UnifiedFinding]) -> list[UnifiedFinding]:
    seen: set[tuple[str, int, str, str, str]] = set()
    unique: list[UnifiedFinding] = []
    for f in findings:
        key = (f.file, f.line, f.phase, f.rule_id, f.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    unique.sort(
        key=lambda f: (
            SEVERITY_ORDER.get(f.severity, 9),
            f.file,
            f.line,
            PHASE_ORDER.get(f.phase, 9),
            f.rule_id,
        )
    )
    return unique


def run_text_craft(
    targets: list[str],
    *,
    only: str = "both",
    wording_surface: str = "auto",
    typography_surface: str = "auto",
    include_doc_comments: bool = False,
    max_words: int | None = None,
    no_link_check: bool = False,
    strict_cjk_spacing: bool = False,
    check_markdown_units: bool = False,
    wording_config: str | None = None,
    typography_config: str | None = None,
    wording_scanner: str | None = None,
    typography_scanner: str | None = None,
    allow_partial: bool = False,
    search_roots: list[Path] | None = None,
) -> tuple[list[UnifiedFinding], list[ScannerStatus], list[str]]:
    """Run enabled companion scanners and return (findings, statuses, fatal_errors)."""
    wording_targets, typography_targets = route_targets(targets)
    want_wording = only in ("both", "wording")
    want_typography = only in ("both", "typography")

    statuses: list[ScannerStatus] = []
    errors: list[str] = []
    combined: list[UnifiedFinding] = []
    ran_count = 0
    missing_needed = 0

    if want_wording:
        if not wording_targets:
            statuses.append(ScannerStatus("wording", "skipped", None, "no matching files"))
        else:
            scanner_path = discover_companion_scanner(
                "plain-wording",
                "scan_wording.py",
                explicit_path=wording_scanner,
                search_roots=search_roots,
            )
            if scanner_path is None:
                missing_needed += 1
                msg = "plain-wording scanner not found (install plain-wording or pass --wording-scanner)"
                statuses.append(ScannerStatus("wording", "missing", None, msg))
                if not allow_partial:
                    errors.append(msg)
            else:
                cmd = [
                    sys.executable,
                    str(scanner_path),
                    "--surface",
                    wording_surface,
                    "--format",
                    "json",
                ]
                if include_doc_comments:
                    cmd.append("--include-doc-comments")
                if max_words is not None:
                    cmd.extend(["--max-words", str(max_words)])
                if no_link_check:
                    cmd.append("--no-link-check")
                if wording_config:
                    cmd.extend(["--config", wording_config])
                cmd.extend(["--", *wording_targets])
                raw = invoke_scanner_json(cmd, "wording")
                items = normalize_wording_findings(raw)
                combined.extend(items)
                ran_count += 1
                statuses.append(ScannerStatus("wording", "ok", str(scanner_path), f"{len(items)} finding(s)"))

    if want_typography:
        if not typography_targets:
            statuses.append(ScannerStatus("typography", "skipped", None, "no matching files"))
        else:
            scanner_path = discover_companion_scanner(
                "typography",
                "scan_typography.py",
                explicit_path=typography_scanner,
                search_roots=search_roots,
            )
            if scanner_path is None:
                missing_needed += 1
                msg = "typography scanner not found (install typography or pass --typography-scanner)"
                statuses.append(ScannerStatus("typography", "missing", None, msg))
                if not allow_partial:
                    errors.append(msg)
            else:
                cmd = [
                    sys.executable,
                    str(scanner_path),
                    "--surface",
                    typography_surface,
                    "--format",
                    "json",
                ]
                if strict_cjk_spacing:
                    cmd.append("--strict-cjk-spacing")
                if check_markdown_units:
                    cmd.append("--check-markdown-units")
                if typography_config:
                    cmd.extend(["--config", typography_config])
                cmd.extend(["--", *typography_targets])
                raw = invoke_scanner_json(cmd, "typography")
                items = normalize_typography_findings(raw)
                combined.extend(items)
                ran_count += 1
                statuses.append(ScannerStatus("typography", "ok", str(scanner_path), f"{len(items)} finding(s)"))

    if ran_count == 0 and missing_needed > 0 and not errors:
        errors.append("no companion scanners available to check the requested targets")

    return deduplicate_and_sort(combined), statuses, errors


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run plain-wording and typography scanners together with unified severity ranking."
    )
    parser.add_argument("targets", nargs="+", help="Files or directories to scan.")
    parser.add_argument(
        "--only",
        choices=("both", "wording", "typography"),
        default="both",
        help="Run both phases or a single phase (default: both).",
    )
    parser.add_argument(
        "--wording-surface",
        choices=("auto", "ui", "docs", "doc-comments"),
        default="auto",
        help="Surface passed to scan_wording.py (default: auto).",
    )
    parser.add_argument(
        "--typography-surface",
        choices=("auto", "prose", "ui", "display"),
        default="auto",
        help="Surface passed to scan_typography.py (default: auto).",
    )
    parser.add_argument(
        "--include-doc-comments",
        action="store_true",
        help="Also scan public doc comments in scan_wording.py.",
    )
    parser.add_argument("--max-words", type=int, default=None, help="Sentence word limit for scan_wording.py.")
    parser.add_argument("--no-link-check", action="store_true", help="Skip Markdown link checks in scan_wording.py.")
    parser.add_argument(
        "--strict-cjk-spacing",
        action="store_true",
        help="Flag every unspaced CJK-Latin boundary in scan_typography.py.",
    )
    parser.add_argument(
        "--check-markdown-units",
        action="store_true",
        help="Check breakable number-unit spaces inside Markdown files.",
    )
    parser.add_argument("--wording-config", help="JSON config file for scan_wording.py.")
    parser.add_argument("--typography-config", help="JSON config file for scan_typography.py.")
    parser.add_argument("--wording-scanner", help="Explicit path to scan_wording.py.")
    parser.add_argument("--typography-scanner", help="Explicit path to scan_typography.py.")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Allow running with only one companion scanner installed when the other is missing.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output human-readable lines or JSON (default: text).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        findings, statuses, errors = run_text_craft(
            args.targets,
            only=args.only,
            wording_surface=args.wording_surface,
            typography_surface=args.typography_surface,
            include_doc_comments=args.include_doc_comments,
            max_words=args.max_words,
            no_link_check=args.no_link_check,
            strict_cjk_spacing=args.strict_cjk_spacing,
            check_markdown_units=args.check_markdown_units,
            wording_config=args.wording_config,
            typography_config=args.typography_config,
            wording_scanner=args.wording_scanner,
            typography_scanner=args.typography_scanner,
            allow_partial=args.allow_partial,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        if args.format == "json":
            payload = {
                "count": 0,
                "scanners": [],
                "errors": [str(exc)],
                "findings": [],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        payload = {
            "count": len(findings),
            "scanners": [asdict(s) for s in statuses],
            "errors": errors,
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        summary = ", ".join(
            f"{s.phase}={s.status}" + (f" ({s.detail})" if s.detail else "")
            for s in statuses
        )
        print(f"Scanners: {summary}")
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 2
        if not findings:
            print("OK: 0 text-craft findings.")
        else:
            for f in findings:
                print(f"{f.file}:{f.line}: [{f.severity}] [{f.phase}:{f.surface}] {f.rule_id}: {f.message}")
                if f.snippet:
                    print(f"  > {f.snippet}")
            print(f"\nFound {len(findings)} text-craft issue(s).")

    if errors:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
