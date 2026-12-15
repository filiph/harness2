#!/usr/bin/env python3
"""dart_verify.py — single-pass Dart/Flutter static analysis, format/diff check, and test discovery.

Runs `dart analyze` ONCE, summarizes all diagnostics without truncating errors, warnings,
or target/changed-file issues, groups unchanged-file infos by rule, runs a non-mutating
format check on changed `.dart` files, inspects `git status`/`git diff --stat`, flags newly
added `print`/`debugPrint` calls, and separates direct vs related `*_test.dart` matches.

Exit codes:
  0  No errors/warnings repo-wide and no diagnostics in changed/target files.
  1  Errors or warnings found, or any diagnostic found in changed/target files.
  2  Tool/environment failure (missing pubspec.yaml, missing dart SDK, timeout, analyzer crash).
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DIAG_RE = re.compile(
    r"^\s*(error|warning|info)\s+[-•]\s+(.+?):(\d+):(\d+)\s+[-•]\s+(.+?)\s+[-•]\s+([A-Za-z0-9_]+)\s*$",
    re.IGNORECASE,
)
DEBUG_PRINT_RE = re.compile(r"\b(?:print|debugPrint)\s*\(")
GENERATED_SUFFIXES = (".g.dart", ".freezed.dart", ".mocks.dart")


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


def run_cmd(cmd: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def normalize_rel_path(path_str: str, project_root: Path) -> str:
    p = Path(path_str)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(project_root.resolve()).as_posix()
        except ValueError:
            return p.as_posix()
    return Path(os.path.normpath(path_str)).as_posix().lstrip("./")


def collect_git_info(project_root: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "in_git_repo": False,
        "status_lines": [],
        "diff_stat": "",
        "changed_files": [],
        "changed_dart_files": [],
        "added_debug_prints": [],
    }
    if not shutil.which("git"):
        return info
    try:
        top = run_cmd(["git", "rev-parse", "--show-toplevel"], project_root, timeout=10)
    except (subprocess.TimeoutExpired, OSError):
        return info
    if top.returncode != 0:
        return info

    git_root = Path(top.stdout.strip()).resolve()
    proj_resolved = project_root.resolve()
    info["in_git_repo"] = True

    def to_proj_rel(git_rel: str) -> str | None:
        full = (git_root / git_rel).resolve()
        try:
            return full.relative_to(proj_resolved).as_posix()
        except ValueError:
            return None

    status_proc = run_cmd(["git", "status", "--porcelain", "-uall"], project_root, timeout=15)
    if status_proc.returncode == 0:
        info["status_lines"] = [line for line in status_proc.stdout.splitlines() if line.strip()]

    diff_stat_proc = run_cmd(["git", "diff", "--stat"], project_root, timeout=15)
    if diff_stat_proc.returncode == 0:
        info["diff_stat"] = diff_stat_proc.stdout.strip()

    changed_set: set[str] = set()
    untracked_dart: list[str] = []
    for args, is_untracked in (
        (["git", "diff", "--name-only"], False),
        (["git", "diff", "--cached", "--name-only"], False),
        (["git", "ls-files", "--others", "--exclude-standard"], True),
    ):
        proc = run_cmd(args, project_root, timeout=15)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                line = line.strip()
                if not line:
                    continue
                rel = to_proj_rel(line)
                if rel and (project_root / rel).exists():
                    changed_set.add(rel)
                    if is_untracked and rel.endswith(".dart"):
                        untracked_dart.append(rel)

    changed_files = sorted(changed_set)
    changed_dart = [p for p in changed_files if p.endswith(".dart")]
    info["changed_files"] = changed_files
    info["changed_dart_files"] = changed_dart

    # Check added lines in unified diff (unstaged + staged) for newly introduced print/debugPrint calls.
    seen_prints: set[tuple[str, int, str]] = set()
    if changed_dart:
        for diff_args in (
            ["git", "diff", "-U0", "--", *changed_dart],
            ["git", "diff", "--cached", "-U0", "--", *changed_dart],
        ):
            diff_proc = run_cmd(diff_args, project_root, timeout=15)
            if diff_proc.returncode != 0:
                continue
            current_file: str | None = None
            current_line = 0
            for raw in diff_proc.stdout.splitlines():
                if raw.startswith("+++ b/"):
                    current_file = to_proj_rel(raw[6:].strip())
                elif raw.startswith("@@ "):
                    m = re.search(r"\+(\d+)", raw)
                    if m:
                        current_line = int(m.group(1))
                elif raw.startswith("+") and not raw.startswith("+++"):
                    added_text = raw[1:]
                    if not added_text.lstrip().startswith("//") and DEBUG_PRINT_RE.search(
                        added_text
                    ):
                        key = (current_file or "?", current_line, added_text.strip())
                        if key not in seen_prints:
                            seen_prints.add(key)
                            info["added_debug_prints"].append(
                                {
                                    "file": key[0],
                                    "line": key[1],
                                    "text": key[2],
                                }
                            )
                    current_line += 1

    # Also scan newly created untracked .dart files for print/debugPrint calls.
    for rel in sorted(set(untracked_dart)):
        try:
            text = (project_root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if not line.lstrip().startswith("//") and DEBUG_PRINT_RE.search(line):
                key = (rel, idx, line.strip())
                if key not in seen_prints:
                    seen_prints.add(key)
                    info["added_debug_prints"].append(
                        {"file": key[0], "line": key[1], "text": key[2]}
                    )
    return info


def check_format(
    project_root: Path,
    dart_cmd: list[str],
    dart_files: list[str],
) -> dict[str, Any]:
    existing = [f for f in dart_files if f.endswith(".dart") and (project_root / f).is_file()]
    if not existing:
        return {"checked": [], "unformatted": [], "status": "skipped"}
    try:
        proc = run_cmd(
            [*dart_cmd, "format", "--output=none", "--set-exit-if-changed", *existing],
            project_root,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"checked": existing, "unformatted": [], "status": f"error: {exc}"}

    if proc.returncode == 0:
        return {"checked": existing, "unformatted": [], "status": "ok"}

    unformatted: list[str] = []
    for line in proc.stdout.splitlines():
        m = re.match(r"^Changed\s+(.+)$", line.strip())
        if m:
            unformatted.append(normalize_rel_path(m.group(1).strip(), project_root))
    if unformatted:
        return {
            "checked": existing,
            "unformatted": sorted(set(unformatted)),
            "status": "needs_format",
        }
    return {"checked": existing, "unformatted": [], "status": f"exit_{proc.returncode}"}


def discover_related_tests(
    project_root: Path,
    pkg_name: str | None,
    target_dart_files: list[str],
) -> tuple[list[str], list[str]]:
    test_root = project_root / "test"
    if not test_root.is_dir() or not target_dart_files:
        return [], []

    all_test_files = sorted(
        p.relative_to(project_root).as_posix() for p in test_root.rglob("*_test.dart")
    )
    if not all_test_files:
        return [], []

    test_contents: dict[str, str] = {}
    for tf in all_test_files:
        try:
            test_contents[tf] = (project_root / tf).read_text(encoding="utf-8", errors="replace")
        except OSError:
            test_contents[tf] = ""

    tier1: set[str] = set()
    tier2: set[str] = set()

    lib_targets: list[str] = []
    for f in target_dart_files:
        if any(f.endswith(sfx) for sfx in GENERATED_SUFFIXES):
            continue
        if f.startswith("test/") and f.endswith("_test.dart") and (project_root / f).is_file():
            tier1.add(f)
        elif f.startswith("lib/") and f.endswith(".dart"):
            lib_targets.append(f)

    if not lib_targets:
        return sorted(tier1), []

    # Build 1-hop reverse importers within lib/ for modified lib files.
    lib_import_needles: dict[str, set[str]] = {}
    for lt in lib_targets:
        rel_in_lib = lt[4:]  # strip "lib/"
        needles = {rel_in_lib}
        if pkg_name:
            needles.add(f"package:{pkg_name}/{rel_in_lib}")
        lib_import_needles[lt] = needles

    reverse_lib_files: set[str] = set()
    lib_dir = project_root / "lib"
    hub_stems = {"main", "app", "routes", "router"}
    internal_import_re = (
        re.compile(
            rf"^\s*(?:import|export)\s+['\"](?:package:{re.escape(pkg_name)}/|(?!(?:package|dart):)[^'\"]+\.dart)",
            re.MULTILINE,
        )
        if pkg_name
        else re.compile(
            r"^\s*(?:import|export)\s+['\"](?!(?:package|dart):)[^'\"]+\.dart",
            re.MULTILINE,
        )
    )
    if lib_dir.is_dir():
        for lib_file in lib_dir.rglob("*.dart"):
            rel_posix = lib_file.relative_to(project_root).as_posix()
            if rel_posix in lib_targets or any(
                rel_posix.endswith(sfx) for sfx in GENERATED_SUFFIXES
            ):
                continue
            # Skip top-level entry/router hubs and high-fan-in files so edits to a
            # single screen/widget do not pull in unrelated whole-app suites.
            if lib_file.parent == lib_dir and lib_file.stem in hub_stems:
                continue
            try:
                head = lib_file.read_text(encoding="utf-8", errors="replace")[:8192]
            except OSError:
                continue
            if len(internal_import_re.findall(head)) >= 8:
                continue
            for needles in lib_import_needles.values():
                if any(n in head for n in needles):
                    reverse_lib_files.add(rel_posix)
                    break

    reverse_needles: set[str] = set()
    for rf in reverse_lib_files:
        rel_in_lib = rf[4:]
        reverse_needles.add(rel_in_lib)
        if pkg_name:
            reverse_needles.add(f"package:{pkg_name}/{rel_in_lib}")

    generic_top_dirs = {"features", "feature", "modules", "module", "src", "core", "shared"}

    for lt in lib_targets:
        p = Path(lt)
        stem = p.stem
        parent_name = p.parent.name if p.parent != Path("lib") else ""
        rel_dir_in_lib = p.parent.as_posix()[4:].strip("/")
        feature_dir_in_lib = ""
        if rel_dir_in_lib:
            dir_parts = [part for part in rel_dir_in_lib.split("/") if part]
            while dir_parts:
                if len(dir_parts) == 1 and dir_parts[0] in generic_top_dirs:
                    break
                candidate = "/".join(dir_parts)
                if (test_root / candidate).is_dir():
                    feature_dir_in_lib = candidate
                    break
                dir_parts.pop()
        direct_needles = lib_import_needles[lt]

        for tf in all_test_files:
            tf_path = Path(tf)
            tf_stem = tf_path.stem
            content = test_contents[tf]

            # Tier 1 (Direct): directly imports the changed file or matches <stem>_test.dart.
            if any(n in content for n in direct_needles) or tf_stem == f"{stem}_test":
                tier1.add(tf)
                continue

            # Tier 2 (Related): matches <parent_dir>_test.dart, mirrored/parent feature dir, or 1-hop caller.
            if (
                (parent_name and tf_stem == f"{parent_name}_test")
                or any(rn in content for rn in reverse_needles)
                or (rel_dir_in_lib and tf.startswith(f"test/{rel_dir_in_lib}/"))
                or (feature_dir_in_lib and tf.startswith(f"test/{feature_dir_in_lib}/"))
            ):
                tier2.add(tf)

    tier2 -= tier1
    return sorted(tier1), sorted(tier2)


def run_analyze(
    project_root: Path,
    dart_cmd: list[str],
    targets: list[str],
    targets_only: bool,
    timeout: int,
) -> tuple[int, str, list[dict[str, Any]]]:
    cmd = [*dart_cmd, "analyze"]
    if targets_only and targets:
        cmd.extend(targets)
    proc = run_cmd(cmd, project_root, timeout=timeout)
    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    diagnostics: list[dict[str, Any]] = []
    for line in combined.splitlines():
        m = DIAG_RE.match(line)
        if not m:
            continue
        severity, raw_path, line_no, col_no, message, code = m.groups()
        diagnostics.append(
            {
                "severity": severity.lower(),
                "file": normalize_rel_path(raw_path.strip(), project_root),
                "line": int(line_no),
                "col": int(col_no),
                "message": message.strip(),
                "code": code.strip(),
                "raw": line.strip(),
            }
        )
    return proc.returncode, combined, diagnostics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Single-pass Dart/Flutter analyzer, format/diff checker, and test discoverer."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Optional file/directory paths to focus on (defaults to git-changed .dart files).",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Starting directory inside the Dart/Flutter project (default: current directory).",
    )
    parser.add_argument(
        "--targets-only",
        action="store_true",
        help="Pass only target/changed files to `dart analyze` instead of analyzing the whole package.",
    )
    parser.add_argument(
        "--show-all-infos",
        action="store_true",
        help="Print every unchanged-file info diagnostic instead of grouping by rule.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="Timeout in seconds for `dart analyze` (default: 180).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    args = parser.parse_args(argv)

    start_path = Path(args.paths[0]) if args.paths else Path(args.root)
    project_root = find_project_root(start_path)
    if project_root is None:
        print(f"ERROR: No pubspec.yaml found at or above {start_path.resolve()}", file=sys.stderr)
        return 2

    pkg_name, is_flutter = parse_pubspec(project_root)
    dart_cmd = resolve_tool_cmd(project_root, "dart")
    if dart_cmd is None:
        print("ERROR: `dart` executable not found on PATH.", file=sys.stderr)
        return 2
    test_tool = "flutter" if is_flutter else "dart"
    test_cmd = resolve_tool_cmd(project_root, test_tool) or [test_tool]

    git_info = collect_git_info(project_root)
    if args.paths:
        target_files = sorted({normalize_rel_path(p, project_root) for p in args.paths})
    else:
        target_files = list(git_info["changed_dart_files"])

    missing_pkg_config = not (project_root / ".dart_tool" / "package_config.json").is_file()

    try:
        rc, raw_output, diagnostics = run_analyze(
            project_root=project_root,
            dart_cmd=dart_cmd,
            targets=target_files,
            targets_only=args.targets_only,
            timeout=args.timeout,
        )
    except subprocess.TimeoutExpired:
        print(
            f"ERROR: `{' '.join(dart_cmd)} analyze` timed out after {args.timeout}s. "
            "Retry once with `--targets-only` on changed files.",
            file=sys.stderr,
        )
        return 2
    except OSError as exc:
        print(f"ERROR: Failed to invoke `{' '.join(dart_cmd)} analyze`: {exc}", file=sys.stderr)
        return 2

    # Guard against unparsed analyzer crash / bad CLI failure.
    if rc != 0 and not diagnostics:
        print(
            f"ERROR: `{' '.join(dart_cmd)} analyze` exited with code {rc} and no parsed diagnostics.",
            file=sys.stderr,
        )
        if missing_pkg_config:
            print(
                f"HINT: .dart_tool/package_config.json is missing; run `{' '.join(test_cmd)} pub get` once.",
                file=sys.stderr,
            )
        head_lines = raw_output.splitlines()[:80]
        if head_lines:
            print("\n".join(head_lines), file=sys.stderr)
        return 2

    target_set = set(target_files)
    errors = [d for d in diagnostics if d["severity"] == "error"]
    warnings = [d for d in diagnostics if d["severity"] == "warning"]
    infos = [d for d in diagnostics if d["severity"] == "info"]

    sdk_deprecation_re = re.compile(
        r"package:flutter/(?:material|cupertino)\.dart", re.IGNORECASE
    )

    def is_sdk_deprecation_info(d: dict[str, Any]) -> bool:
        return (
            d["severity"] == "info"
            and d.get("code") == "deprecated_member_use"
            and bool(sdk_deprecation_re.search(d.get("message", "")))
        )

    target_diags = [
        d for d in diagnostics if d["file"] in target_set and not is_sdk_deprecation_info(d)
    ]
    target_infos = [d for d in infos if d["file"] in target_set and not is_sdk_deprecation_info(d)]
    other_infos = [
        d for d in infos if d["file"] not in target_set or is_sdk_deprecation_info(d)
    ]
    other_info_by_code = collections.Counter(d["code"] for d in other_infos)

    format_info = check_format(project_root, dart_cmd, target_files)
    tier1_tests, tier2_tests = discover_related_tests(project_root, pkg_name, target_files)
    direct_test_command = (
        f"{' '.join(test_cmd)} test {' '.join(tier1_tests)}" if tier1_tests else None
    )

    is_clean = len(errors) == 0 and len(warnings) == 0 and len(target_diags) == 0

    payload = {
        "project_root": str(project_root),
        "package_name": pkg_name,
        "is_flutter": is_flutter,
        "analyze_scope": "targets_only" if (args.targets_only and target_files) else "full_package",
        "analyze_exit_code": rc,
        "clean": is_clean,
        "missing_package_config": missing_pkg_config,
        "counts": {
            "errors": len(errors),
            "warnings": len(warnings),
            "infos": len(infos),
            "target_diagnostics": len(target_diags),
        },
        "target_files": target_files,
        "errors": errors,
        "warnings": warnings,
        "target_infos": target_infos,
        "unchanged_info_summary": dict(other_info_by_code.most_common()),
        "format": format_info,
        "git": git_info,
        "tests": {
            "direct": tier1_tests,
            "related": tier2_tests,
            "direct_command": direct_test_command,
        },
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0 if is_clean else 1

    print(
        f"PROJECT: {pkg_name or project_root.name} ({'flutter' if is_flutter else 'dart'}) @ {project_root}"
    )
    if missing_pkg_config:
        print(
            f"HINT: .dart_tool/package_config.json missing; run `{' '.join(test_cmd)} pub get` if resolution fails."
        )

    print("\n== GIT STATUS ==")
    if not git_info["in_git_repo"]:
        print("(not a git repository)")
    elif not git_info["status_lines"]:
        print("(clean working tree)")
    else:
        for line in git_info["status_lines"]:
            print(f"  {line}")
        if git_info["diff_stat"]:
            print("\n" + git_info["diff_stat"])

    print(f"\n== ANALYZE ({payload['analyze_scope']}) ==")
    print(
        f"Summary: {len(errors)} error(s), {len(warnings)} warning(s), "
        f"{len(infos)} info(s) total; {len(target_diags)} issue(s) in target/changed file(s)."
    )

    if errors:
        print("\nErrors:")
        for d in errors:
            print(f"  {d['raw']}")
    if warnings:
        print("\nWarnings:")
        for d in warnings:
            print(f"  {d['raw']}")
    if target_infos:
        print("\nInfos in target/changed file(s):")
        for d in target_infos:
            print(f"  {d['raw']}")
    if other_infos:
        if args.show_all_infos:
            print("\nInfos in unchanged file(s):")
            for d in other_infos:
                print(f"  {d['raw']}")
        else:
            summary_parts = [f"{code}: {cnt}" for code, cnt in other_info_by_code.most_common()]
            print(f"Unchanged-file infos (grouped): {', '.join(summary_parts)}")

    if format_info["status"] != "skipped":
        print("\n== FORMAT CHECK (advisory, changed .dart files) ==")
        if format_info["status"] == "ok":
            print(f"OK ({len(format_info['checked'])} file(s))")
        elif format_info["status"] == "needs_format":
            print(
                "Differs from `dart format` (preview with `dart format --output=show <file> | diff -u <file> -` before formatting):"
            )
            for f in format_info["unformatted"]:
                print(f"  {f}")
        else:
            print(f"Format check status: {format_info['status']}")

    if git_info["added_debug_prints"]:
        print("\n== DIFF CHECK (advisory) ==")
        print("Newly added print/debugPrint calls detected in diff:")
        for item in git_info["added_debug_prints"]:
            print(f"  {item['file']}:{item['line']}  {item['text']}")

    print("\n== SUGGESTED TESTS ==")
    if tier1_tests:
        print("Direct matches:")
        for t in tier1_tests:
            print(f"  {t}")
        print(f"Run (direct): {direct_test_command}")
    else:
        print(
            "Direct matches: (none — check whether to add a focused unit/widget test for behavioral changes)"
        )
    if tier2_tests:
        shown_t2 = tier2_tests[:10]
        print("Related caller/feature tests (pick feature-relevant files):")
        for t in shown_t2:
            print(f"  {t}")
        if len(tier2_tests) > len(shown_t2):
            print(f"  ... (+{len(tier2_tests) - len(shown_t2)} more)")
        if not tier1_tests:
            print(f"Test runner: {' '.join(test_cmd)} test <path>")
    elif not tier1_tests:
        print(
            f"(No automatic test match found; inspect `test/` or run `{' '.join(test_cmd)} test <path>`.)"
        )

    return 0 if is_clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
