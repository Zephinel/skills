#!/usr/bin/env python3
"""Fixture helper script with intentional user-facing wording defects for eval Case 18."""

from __future__ import annotations

import sys


def format_count(count: int) -> str:
    return f"Processed {count} item(s) because hostname is not configured.."


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Blocked by the report formatter extension: input file can be written only after setup; go back to config.", file=sys.stderr)
        return 2
    print(format_count(len(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
