# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""harness2-consolidate: Synthesize a general-purpose Generation from H_gen and the Experience Library."""

from __future__ import annotations

import argparse
import difflib
import re
import shutil
import sys
import tempfile
from pathlib import Path

from .. import config
from ..benchmarks.flutter import FlutterAdapter
from ..core import schedule as SCHED
from ..core import tree as HT
from ..core.proposer import Proposer
from ..core.spec import resolve_channel_model
from ..substrate.opencode_v2 import OPENCODE_V2_SURFACE

CONSOLIDATE_MISSION = """\
You are synthesizing a clean, general-purpose Flutter and Dart canonical harness Generation.

# WHAT YOU HAVE
- `context/base_harness/`: The starting baseline harness (read-only reference).
- `context/harness/`: YOUR WORKING COPY of the harness. Edit its files in place.
- `context/library/`: The accumulated Experience Library from training tasks.
  Browse `INDEX.md`, open individual tasks under `harnesses/`, and inspect `EXPERIENCE.md`.

# YOUR GOAL
Synthesize ONE compact, general-purpose canonical harness that will be used across many different Flutter repositories:
1. Promote and merge components, skills, guardrails, and helper scripts that showed clear, evidence-backed improvements across multiple tasks.
2. STRIP all single-task or single-repository specifics (e.g. private app package names like `package:my_app/...`, local file paths, task-specific classes or bug fixes). Public ecosystem packages (like `flutter_test`, `riverpod`, `path`, `freezed`, `go_router`) are welcome whenever the guidance transfers across repositories.
3. PRESERVE or ADD verified local machine and environment facts in `LongTermMEMORY.md` or `tool_descriptions/tool_guidance.md` (e.g. installed CLI tools and locations, macOS command nuances, slow commands like cold `flutter test` or `build_runner`, daemon quirks) since this harness is bred for this computer.
4. Deduplicate overlapping skills and guardrails; keep always-on prose lean and well under the 24,000 character cap.
5. DO NOT BUREAUCRATIZE the always-on prompts (`systemprompt.md`, `guardrails.md`). NEVER add hardcoded skill trigger lists or conditional "When X, load Y" bullet points. OpenCode discovers skills dynamically from their frontmatter descriptions. Forcing procedural skill invocation bloats turns, doubles latency, and severely regresses performance on straightforward tasks.
6. ALL helper scripts MUST live strictly inside their respective skill directory (`skills/<skill_name>/scripts/<helper>.py`). NEVER create or promote helper scripts in the root `scripts/` directory; keep the harness root clean and modular.

# HOW TO OUTPUT
Edit the files in `context/harness/` directly.
Then reply with a `<changelog>` block documenting every added, modified, or removed component, citing the library evidence or experience that motivated it:

<changelog>
- added|modified|removed: <component path> -> <justification and library evidence>
</changelog>
"""


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="harness2-consolidate",
        description="Synthesize a general-purpose Generation from H_gen and the Experience Library.",
    )
    p.add_argument(
        "--base",
        type=Path,
        required=True,
        help="Path to starting base harness (e.g. gym/flutter/generations/gen0)",
    )
    p.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output destination for the candidate Generation (e.g. gym/flutter/generations/gen1)",
    )
    p.add_argument(
        "--library",
        type=Path,
        action="append",
        default=[],
        help="Path to an explicit Experience Library directory (can be repeated)",
    )
    p.add_argument(
        "--runs-dir",
        type=Path,
        default=None,
        help="Locate library automatically from runs root (e.g. runs/flutter-cycle1)",
    )
    p.add_argument("--k", type=int, default=1, help="Scale budget of the discovery sweep")
    p.add_argument("--mode", default="parallel", help="Mode of the discovery sweep (parallel/agg)")
    p.add_argument(
        "--split", default="train", help="Split name of the discovery sweep (default: train)"
    )
    p.add_argument("--force", action="store_true", help="Overwrite existing --out directory")
    return p


def consolidate(
    base_dir: Path,
    out_dir: Path,
    library_dirs: list[Path],
    *,
    proposer: Proposer | None = None,
    force: bool = False,
) -> Path:
    base_dir = Path(base_dir).resolve()
    out_dir = Path(out_dir).resolve()
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Base harness directory missing: {base_dir}")
    if out_dir.exists() and not force:
        raise FileExistsError(f"Output directory exists: {out_dir}; pass --force to overwrite")

    valid_libs = [Path(d).resolve() for d in library_dirs if Path(d).is_dir()]
    if not valid_libs:
        raise FileNotFoundError(
            f"No valid library directories found in {library_dirs}; check --library or --runs-dir"
        )

    # Validate base tree first
    surface = OPENCODE_V2_SURFACE
    base_tree = HT.read_tree(surface, base_dir)
    HT.validate(surface, base_tree)

    # Stage consolidation context
    tmp_ctx = Path(tempfile.mkdtemp(prefix="harness2-consolidate-"))
    try:
        ctx_dir = tmp_ctx / "context"
        ctx_dir.mkdir(parents=True)
        # 1. base harness
        HT.write_tree(surface, base_tree, ctx_dir / "base_harness", stubs=False)
        # 2. mutable working copy
        HT.write_tree(surface, base_tree, ctx_dir / "harness", stubs=False)
        # 3. combined library
        dest_lib = ctx_dir / "library"
        dest_lib.mkdir(parents=True)
        (dest_lib / "harnesses").mkdir()
        combined_index = ["# Consolidated Experience Library\n"]
        for lib in valid_libs:
            idx = lib / "INDEX.md"
            if idx.is_file():
                combined_index.append(idx.read_text(encoding="utf-8", errors="replace"))
            h_dir = lib / "harnesses"
            if h_dir.is_dir():
                for task_entry in h_dir.iterdir():
                    if task_entry.is_dir():
                        target = dest_lib / "harnesses" / task_entry.name
                        shutil.copytree(task_entry, target, dirs_exist_ok=True)
        (dest_lib / "INDEX.md").write_text("\n\n---\n\n".join(combined_index), encoding="utf-8")

        # Set up proposer
        prop = proposer
        if prop is None:
            model = (
                config.PROPOSER_MODEL_BY_CHANNEL.get("opencode_v2")
                or config.IMPROVER_MODEL
                or "openrouter/google/gemini-4-hydrogen"
            )
            spec = resolve_channel_model("opencode_v2", model, effort="")
            prop = Proposer(spec)

        # Run consolidation session with validation retry
        new_tree: HT.Tree | None = None
        reply_text = ""
        err = ""
        for attempt in range(1, 3):
            mission = CONSOLIDATE_MISSION
            if err:
                mission += f"\n\n# YOUR PREVIOUS ATTEMPT WAS REJECTED\n\n{err}\n\nFix it in `context/harness/` and reply again."
            reply = prop.call(
                mission,
                ctx_dir,
                f"consolidate.a{attempt}",
                harvest="context/harness",
            )
            reply_text = reply.text
            if reply.workspace is None:
                err = "No workspace returned; edit files in `context/harness/`."
                continue
            rejected: list[str] = []
            cand = HT.read_tree(surface, reply.workspace, rejected=rejected)
            if not cand:
                err = "`context/harness/` returned empty; edit the files, do not delete all."
                continue
            if rejected:
                err = f"Files off editable surface: {', '.join(sorted(rejected)[:4])}."
                HT.write_tree(surface, cand, ctx_dir / "harness")
                continue
            HT.autotrigger(surface, cand)
            try:
                HT.validate(surface, cand)
                FlutterAdapter.validate_static_tree(cand)
            except ValueError as exc:
                err = str(exc)
                HT.write_tree(surface, cand, ctx_dir / "harness")
                continue
            new_tree = cand
            break

        if new_tree is None:
            raise RuntimeError(f"Consolidation failed validation after 2 attempts: {err}")

        # Write validated candidate Generation
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        HT.write_tree(surface, new_tree, out_dir, stubs=True)

        # Compute diff and save CONSOLIDATION.md
        diff_lines = list(
            difflib.unified_diff(
                HT.always_on_text(surface, base_tree).splitlines(keepends=True),
                HT.always_on_text(surface, new_tree).splitlines(keepends=True),
                fromfile="base/always_on",
                tofile="candidate/always_on",
            )
        )
        changelog_match = re.search(r"<changelog>(.*?)</changelog>", reply_text, re.DOTALL)
        changelog = changelog_match.group(1).strip() if changelog_match else reply_text.strip()

        doc = [
            f"# Generation Candidate: {out_dir.name}",
            f"Synthesized from base `{base_dir.name}` across {len(valid_libs)} library domain(s).\n",
            "## Changelog",
            changelog,
            "",
            "## Always-on Unified Diff",
            "```diff",
            "".join(diff_lines) or "# No always-on changes.",
            "```",
        ]
        (out_dir / "CONSOLIDATION.md").write_text("\n".join(doc) + "\n", encoding="utf-8")
        print(f"Candidate Generation successfully created at: {out_dir}")
        print(f"Review changelog at: {out_dir / 'CONSOLIDATION.md'}")
        return out_dir
    finally:
        shutil.rmtree(tmp_ctx, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    lib_dirs = list(args.library)
    if args.runs_dir:
        runs_dir = Path(args.runs_dir).resolve()
        mode_token = SCHED.mode_token(args.mode)
        # Library path pattern: <runs_dir>/flutter/library/flutter/k<k>-oc2[-<split>]/<mode>/<domain>
        split_suffix = f"-{args.split}" if args.split != "all" else ""
        candidate = (
            runs_dir
            / "flutter"
            / "library"
            / "flutter"
            / f"k{args.k}-oc2{split_suffix}"
            / mode_token
            / "flutter"
        )
        if candidate.is_dir():
            lib_dirs.append(candidate)
        else:
            # Fallback search for any existing domain dirs
            parent = (
                runs_dir
                / "flutter"
                / "library"
                / "flutter"
                / f"k{args.k}-oc2{split_suffix}"
                / mode_token
            )
            if parent.is_dir():
                for d in parent.iterdir():
                    if d.is_dir():
                        lib_dirs.append(d)

    try:
        consolidate(args.base, args.out, lib_dirs, force=args.force)
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
