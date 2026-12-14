#!/usr/bin/env python3
"""dart_sort.py — member ordering and sorting helper for Dart classes using sortdart.

Runs `sortdart` with `--sort-constructors-first` to ensure idiomatic Dart class ordering:
  - Static members and constants first
  - Constructors (including named and factory constructors) at the top
  - Public fields and getters/setters before private fields
  - Public methods before private helper methods

Exit codes:
  0  File(s) sorted (or successfully formatted in-place).
  1  File(s) not sorted (when run with --check).
  2  Tool or execution error.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def resolve_sortdart_cmd() -> list[str] | None:
    # 1. On PATH
    exe = shutil.which("sortdart")
    if exe:
        return [exe]

    # 2. In Dart global pub-cache bin
    known_paths = [
        Path.home() / "Library/Application Support/Dart/install/bin/sortdart",
        Path.home() / ".pub-cache/bin/sortdart",
    ]
    for p in known_paths:
        if p.is_file() and os.access(p, os.X_OK):
            return [str(p)]

    # 3. Fallback to dart pub global run
    dart = shutil.which("dart")
    if dart:
        return [dart, "pub", "global", "run", "sort_dart_members:sortdart"]

    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check or apply member ordering in Dart files using sortdart."
    )
    parser.add_argument(
        "files",
        nargs="+",
        help="One or more .dart file paths to check or sort.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check whether file(s) are sorted without modifying them.",
    )
    parser.add_argument(
        "-w",
        "--overwrite",
        action="store_true",
        help="Overwrite the file(s) with sorted contents in-place.",
    )
    parser.add_argument(
        "--constructors-first",
        action="store_true",
        default=True,
        help="Sort constructors before fields (default: True).",
    )
    args = parser.parse_args(argv)

    cmd_base = resolve_sortdart_cmd()
    if cmd_base is None:
        print(
            "ERROR: `sortdart` executable not found. Activate it with:\n"
            "  dart pub global activate sort_dart_members",
            file=sys.stderr,
        )
        return 2

    flags = []
    if args.constructors - first:
        flags.append("--sort-constructors-first")
    if args.overwrite:
        flags.append("--overwrite")
    elif args.check:
        flags.append("--check")

    overall_rc = 0
    for f in args.files:
        p = Path(f)
        if not p.is_file():
            print(f"WARNING: File not found: {f}", file=sys.stderr)
            continue

        cmd = [*cmd_base, *flags, str(p)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        except (subprocess.TimeoutExpired, OSError) as exc:
            print(f"ERROR: Failed running sortdart on {f}: {exc}", file=sys.stderr)
            return 2

        if proc.returncode != 0:
            overall_rc = proc.returncode
            if proc.stdout.strip():
                print(proc.stdout.strip())
            if proc.stderr.strip():
                print(proc.stderr.strip(), file=sys.stderr)
        else:
            if proc.stdout.strip():
                print(proc.stdout.strip())

    return overall_rc


if __name__ == "__main__":
    raise SystemExit(main())
