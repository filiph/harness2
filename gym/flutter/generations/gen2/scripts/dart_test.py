#!/usr/bin/env python3
"""dart_test.py — run Dart/Flutter tests cleanly with preserved exit code and compact noise.

Auto-selects `flutter test` vs `dart test` (with `fvm` when `.fvmrc` or
`.fvm/fvm_config.json` exists), preserves the runner's exact exit code, keeps
primary test failures/compilation errors/pending-timer stacks intact, and
compacts verbose `leak_tracker` object dumps and repeated identical Flutter
framework exception blocks so failures stay readable without `/tmp` redirects
or `head`/`tail` pipes.

Exit codes:
  0  Tests passed.
  1+ Runner failure exit code (preserved directly).
  2  Tool/environment failure (missing pubspec.yaml, missing SDK, timeout).
"""

from __future__ import annotations

import argparse
import collections
import re
import shutil
import subprocess
import sys
from pathlib import Path

FRAMEWORK_START_RE = re.compile(r"^══╡\s+EXCEPTION CAUGHT BY FLUTTER\b")
FRAMEWORK_END_RE = re.compile(r"^═{20,}\s*$")
LEAK_SECTION_RE = re.compile(r"^(\s*)(notDisposed|notGCed):\s*$")
LEAK_TOTAL_RE = re.compile(r"^(\s*)total:\s*(\d+)\s*$")
LEAK_OBJECTS_RE = re.compile(r"^(\s*)objects:\s*$")
LEAK_CLASS_RE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_<>, ?]*):\s*$")


def find_project_root(start: Path) -> Path | None:
    p = start.resolve()
    if p.is_file():
        p = p.parent
    for candidate in (p, *p.parents):
        if (candidate / "pubspec.yaml").is_file():
            return candidate
    return None


def parse_pubspec(project_root: Path) -> tuple[str | None, bool]:
    pubspec = project_root / "pubspec.yaml"
    text = pubspec.read_text(encoding="utf-8", errors="replace")
    pkg_name: str | None = None
    for line in text.splitlines():
        m = re.match(r"^\s*name:\s*['\"]?([A-Za-z0-9_]+)['\"]?\s*(?:#.*)?$", line)
        if m:
            pkg_name = m.group(1)
            break
    is_flutter = bool(re.search(r"^\s*sdk:\s*flutter\b", text, re.MULTILINE))
    return pkg_name, is_flutter


def resolve_tool_cmd(project_root: Path, tool: str) -> list[str] | None:
    uses_fvm = (project_root / ".fvmrc").is_file() or (
        project_root / ".fvm" / "fvm_config.json"
    ).is_file()
    if uses_fvm and shutil.which("fvm"):
        return ["fvm", tool]
    if shutil.which(tool):
        return [tool]
    return None


def compact_output(text: str, max_leak_objects: int = 8) -> str:
    lines = text.splitlines()
    out: list[str] = []
    seen_framework_blocks: dict[tuple[str, ...], int] = {}

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        # Collapse repeated identical Flutter framework exception boxes after first occurrence.
        if FRAMEWORK_START_RE.match(line):
            j = i + 1
            while j < n and not FRAMEWORK_END_RE.match(lines[j]):
                j += 1
            end_idx = j + 1 if j < n else n
            block = lines[i:end_idx]
            # Signature uses the exception header + first few message lines, stripping dynamic Widget keys.
            sig_lines = [
                re.sub(r"-\[<'[^']*'>\]", "-[<key>]", l.strip())
                for l in block[1:5]
                if l.strip()
            ]
            sig = tuple(sig_lines)
            count = seen_framework_blocks.get(sig, 0) + 1
            seen_framework_blocks[sig] = count
            if count == 1:
                out.extend(block)
            else:
                summary = sig_lines[1] if len(sig_lines) > 1 else (sig_lines[0] if sig_lines else "framework exception")
                out.append(f"[repeated framework exception #{count}: {summary}]")
            i = end_idx
            continue

        # Compact large leak_tracker `notDisposed:` / `notGCed:` object lists while keeping totals & summary.
        if LEAK_SECTION_RE.match(line):
            section_indent = len(line) - len(line.lstrip())
            out.append(line)
            i += 1
            while i < n:
                cur = lines[i]
                if cur.strip() and (len(cur) - len(cur.lstrip())) <= section_indent:
                    break
                out.append(cur)
                if LEAK_OBJECTS_RE.match(cur):
                    objects_indent = len(cur) - len(cur.lstrip())
                    i += 1
                    class_indent: int | None = None
                    class_counts: collections.Counter[str] = collections.Counter()
                    sample_lines: list[str] = []
                    captured_samples = 0
                    total_entries = 0
                    while i < n:
                        obj_line = lines[i]
                        if obj_line.strip() and (len(obj_line) - len(obj_line.lstrip())) <= objects_indent:
                            break
                        if obj_line.strip():
                            cur_indent = len(obj_line) - len(obj_line.lstrip())
                            if class_indent is None:
                                class_indent = cur_indent
                            if cur_indent == class_indent:
                                m = LEAK_CLASS_RE.match(obj_line)
                                cls_name = m.group(2) if m else obj_line.strip().rstrip(":")
                                class_counts[cls_name] += 1
                                total_entries += 1
                                if total_entries <= max_leak_objects:
                                    captured_samples = total_entries
                            if total_entries <= max_leak_objects:
                                sample_lines.append(obj_line)
                        i += 1

                    out.extend(sample_lines)
                    if total_entries > max_leak_objects:
                        pad = " " * (class_indent or (objects_indent + 2))
                        top_summary = ", ".join(
                            f"{cls}: {cnt}" for cls, cnt in class_counts.most_common(12)
                        )
                        extra_classes = len(class_counts) - 12
                        suffix = f", +{extra_classes} more class(es)" if extra_classes > 0 else ""
                        out.append(
                            f"{pad}... ({total_entries - captured_samples} more object(s) omitted; "
                            f"top classes: {top_summary}{suffix})"
                        )
                    continue
                i += 1
            continue

        out.append(line)
        i += 1

    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run `flutter test` or `dart test` cleanly with exact exit code and compact noise."
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Starting directory inside the Dart/Flutter project (default: current directory).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Timeout in seconds for the test command (default: 300).",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Print full uncompacted test output without collapsing leak_tracker or duplicate framework boxes.",
    )
    parser.add_argument(
        "test_args",
        nargs=argparse.REMAINDER,
        help="Arguments passed directly to `flutter test` / `dart test` (paths, --name, etc.).",
    )
    args = parser.parse_args(argv)

    test_args = list(args.test_args)
    if test_args and test_args[0] == "--":
        test_args = test_args[1:]

    start_path = Path(args.root)
    for arg in test_args:
        if not arg.startswith("-") and Path(arg).exists():
            start_path = Path(arg)
            break

    project_root = find_project_root(start_path)
    if project_root is None:
        print(f"ERROR: No pubspec.yaml found at or above {start_path.resolve()}", file=sys.stderr)
        return 2

    _, is_flutter = parse_pubspec(project_root)
    runner = "flutter" if is_flutter else "dart"
    cmd_prefix = resolve_tool_cmd(project_root, runner)
    if cmd_prefix is None:
        print(f"ERROR: `{runner}` executable not found on PATH.", file=sys.stderr)
        return 2

    # Normalize paths relative to project_root when possible, leaving flags untouched.
    normalized_args: list[str] = []
    proj_resolved = project_root.resolve()
    for arg in test_args:
        if not arg.startswith("-"):
            p = Path(arg)
            if p.is_absolute():
                try:
                    arg = p.resolve().relative_to(proj_resolved).as_posix()
                except ValueError:
                    pass
        normalized_args.append(arg)

    cmd = [*cmd_prefix, "test", *normalized_args]
    missing_pkg_config = not (project_root / ".dart_tool" / "package_config.json").is_file()

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=args.timeout,
        )
    except subprocess.TimeoutExpired:
        print(
            f"ERROR: `{' '.join(cmd)}` timed out after {args.timeout}s. "
            "Run a narrower test file or `--plain-name` filter instead of repeating blindly.",
            file=sys.stderr,
        )
        return 2
    except OSError as exc:
        print(f"ERROR: Failed to invoke `{' '.join(cmd)}`: {exc}", file=sys.stderr)
        return 2

    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    if proc.returncode != 0 and missing_pkg_config:
        print(
            f"HINT: .dart_tool/package_config.json is missing; run `{' '.join(cmd_prefix)} pub get` once.",
            file=sys.stderr,
        )

    if args.full:
        if combined:
            print(combined)
    else:
        compacted = compact_output(combined)
        if compacted:
            print(compacted)

    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
