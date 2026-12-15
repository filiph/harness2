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

"""harness2-eval: Zero-adaptation static head-to-head evaluation of Generations."""

from __future__ import annotations

import argparse
import json
import statistics as stats
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from ..benchmarks.flutter import FlutterAdapter
from ..core import tree as HT
from ..preflight import require_ready
from ..substrate.opencode_v2 import OPENCODE_V2_SURFACE


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="harness2-eval",
        description="Zero-adaptation static head-to-head evaluation of Generations on holdout tasks.",
    )
    p.add_argument(
        "--bench",
        required=True,
        choices=("flutter",),
        help="Benchmark to evaluate (currently flutter)",
    )
    p.add_argument(
        "--harness",
        action="append",
        required=True,
        help="Name=Path pair of a Generation to evaluate, e.g. gen0=gym/flutter/generations/gen0 (can be repeated)",
    )
    p.add_argument(
        "--split",
        default="test",
        choices=("all", "train", "test"),
        help="Split to evaluate on (default: test)",
    )
    p.add_argument(
        "--split-file",
        type=Path,
        default=None,
        help="Path to split partition file, e.g. gym/flutter/splits/v1.json",
    )
    p.add_argument("--tasks", default="", help="Comma list of specific task slugs to evaluate")
    p.add_argument(
        "--replicates", type=int, default=1, help="Number of rollouts per (harness, task)"
    )
    p.add_argument(
        "--workers", type=int, default=1, help="Concurrent rollouts across harness/tasks"
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for reports (default: runs/flutter/eval/<timestamp>)",
    )
    p.add_argument(
        "--dry-run", action="store_true", help="Print plan and tasks without running rollouts"
    )
    return p


def parse_harness_arg(args: list[str]) -> dict[str, Path]:
    harnesses = {}
    for item in args:
        if "=" not in item:
            raise ValueError(f"Expected name=path for --harness, got: {item!r}")
        name, _, p = item.partition("=")
        name, p = name.strip(), p.strip()
        path = Path(p).resolve()
        if not path.is_dir():
            raise FileNotFoundError(f"Harness directory does not exist: {path}")
        harnesses[name] = path
    return harnesses


def evaluate_run(
    adapter: FlutterAdapter,
    task_id: str,
    harness_name: str,
    harness_dir: Path,
    replicate: int,
) -> dict:
    run_id = f"eval-{harness_name}-r{replicate}/{task_id}"
    run_dir = adapter.execute(task_id, harness_dir, run_id)
    score_res = adapter.score(run_dir, task_id)
    telemetry = (score_res or {}).get("telemetry") or {}
    return {
        "harness": harness_name,
        "task_id": task_id,
        "replicate": replicate,
        "run_id": run_id,
        "run_dir": str(run_dir),
        "score": score_res,
        "telemetry": telemetry,
    }


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        harnesses = parse_harness_arg(args.harness)
        # Pre-validate all harnesses against OPENCODE_V2_SURFACE before running
        for name, path in harnesses.items():
            t = HT.read_tree(OPENCODE_V2_SURFACE, path)
            HT.validate(OPENCODE_V2_SURFACE, t)

        adapter = FlutterAdapter(split_file=args.split_file)
        require_ready(adapter, judge=False)

        # Select tasks
        all_tasks = adapter.tasks(split=args.split)
        if args.tasks:
            wanted = set(s.strip() for s in args.tasks.split(",") if s.strip())
            task_list = [t for t in all_tasks if t in wanted]
        else:
            task_list = all_tasks

        if not task_list:
            raise ValueError(f"No tasks selected for split={args.split!r}")

        total_rollouts = len(harnesses) * len(task_list) * args.replicates
        print("=== harness2-eval ===")
        print(f"Harnesses: {list(harnesses)}")
        print(f"Tasks ({len(task_list)}): {', '.join(task_list)}")
        print(f"Replicates: {args.replicates} | Total rollouts: {total_rollouts}")

        if args.dry_run:
            print("[dry-run] Exiting without running rollouts.")
            return 0

        # Plan work items
        work_items = []
        for h_name, h_dir in harnesses.items():
            for rep in range(1, args.replicates + 1):
                for tid in task_list:
                    work_items.append((tid, h_name, h_dir, rep))

        results = []
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {
                pool.submit(evaluate_run, adapter, tid, h_name, h_dir, rep): (h_name, tid, rep)
                for tid, h_name, h_dir, rep in work_items
            }
            for fut in as_completed(futs):
                item = futs[fut]
                try:
                    res = fut.result()
                    results.append(res)
                    sc = res.get("score")
                    status = (
                        f"{sc['n_passed']}/{sc['n_criteria']}"
                        if sc and sc.get("n_criteria")
                        else "unscored"
                    )
                    print(f"  [{item[0]}] r{item[2]} {item[1]}: {status}", flush=True)
                except Exception as exc:
                    print(f"  [{item[0]}] r{item[2]} {item[1]} ERROR: {exc}", flush=True)
                    results.append(
                        {
                            "harness": item[0],
                            "task_id": item[1],
                            "replicate": item[2],
                            "error": str(exc),
                        }
                    )

        # Compile summaries per harness
        summaries = {}
        for h_name in harnesses:
            h_runs = [r for r in results if r.get("harness") == h_name]
            graded = [r for r in h_runs if r.get("score") and r["score"].get("n_criteria", 0) > 0]
            ungraded = len(h_runs) - len(graded)
            fracs = [r["score"]["n_passed"] / r["score"]["n_criteria"] for r in graded]
            all_pass = [1 if r["score"].get("all_pass") else 0 for r in graded]

            walls = [r["telemetry"].get("agent_wall_s", 0.0) for r in h_runs if r.get("telemetry")]
            tokens_in = [
                r["telemetry"].get("tokens", {}).get("input", 0)
                for r in h_runs
                if r.get("telemetry")
            ]
            tokens_out = [
                r["telemetry"].get("tokens", {}).get("output", 0)
                for r in h_runs
                if r.get("telemetry")
            ]
            tokens_reason = [
                r["telemetry"].get("tokens", {}).get("reasoning", 0)
                for r in h_runs
                if r.get("telemetry")
            ]
            tokens_cache = [
                r["telemetry"].get("tokens", {}).get("cache_read", 0)
                for r in h_runs
                if r.get("telemetry")
            ]
            costs = [r["telemetry"].get("cost_usd", 0.0) for r in h_runs if r.get("telemetry")]
            steps = [r["telemetry"].get("steps", 0) for r in h_runs if r.get("telemetry")]
            tool_calls = sum(
                r["telemetry"].get("tool_calls", 0) for r in h_runs if r.get("telemetry")
            )
            tool_errors = sum(
                r["telemetry"].get("tool_errors", 0) for r in h_runs if r.get("telemetry")
            )

            summaries[h_name] = {
                "n_runs": len(h_runs),
                "n_graded": len(graded),
                "n_ungraded": ungraded,
                "partial_pct": round(100 * stats.mean(fracs), 2) if fracs else 0.0,
                "all_pass_pct": round(100 * stats.mean(all_pass), 2) if all_pass else 0.0,
                "mean_wall_s": round(stats.mean(walls), 1) if walls else 0.0,
                "median_wall_s": round(stats.median(walls), 1) if walls else 0.0,
                "mean_tokens_in": int(stats.mean(tokens_in)) if tokens_in else 0,
                "mean_tokens_out": int(stats.mean(tokens_out)) if tokens_out else 0,
                "mean_tokens_reason": int(stats.mean(tokens_reason)) if tokens_reason else 0,
                "mean_tokens_cache": int(stats.mean(tokens_cache)) if tokens_cache else 0,
                "total_usd": round(sum(costs), 4),
                "mean_usd": round(stats.mean(costs), 4) if costs else 0.0,
                "mean_steps": round(stats.mean(steps), 1) if steps else 0.0,
                "tool_error_rate": round(tool_errors / tool_calls, 4) if tool_calls else 0.0,
            }

        # Output report
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = args.out_dir or (adapter.spec.runs_root / "eval" / stamp)
        out_dir.mkdir(parents=True, exist_ok=True)

        report_data = {
            "evaluated_at": stamp,
            "split": args.split,
            "tasks": task_list,
            "replicates": args.replicates,
            "summaries": summaries,
            "runs": results,
        }
        (out_dir / "eval_report.json").write_text(
            json.dumps(report_data, indent=2, default=str), encoding="utf-8"
        )

        # Print Markdown table
        lines = [
            f"# Evaluation Report — {stamp}\n",
            "| Harness | Graded | Partial % | All-Pass % | Mean Wall (s) | Mean Tokens (in/out) | Total USD | Mean Steps | Tool Error Rate |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for h_name, s in summaries.items():
            tok = f"{s['mean_tokens_in']:,} / {s['mean_tokens_out']:,}"
            lines.append(
                f"| **{h_name}** | {s['n_graded']}/{s['n_runs']} | {s['partial_pct']:.2f}% | {s['all_pass_pct']:.1f}% | {s['mean_wall_s']}s | {tok} | ${s['total_usd']:.4f} | {s['mean_steps']} | {s['tool_error_rate']:.1%} |"
            )
        md_text = "\n".join(lines)
        (out_dir / "eval_report.md").write_text(md_text + "\n", encoding="utf-8")
        print("\n" + md_text + "\n")
        print(f"Detailed reports saved to: {out_dir}\n")
        print("=" * 80)
        print("STOP: Evaluation results are ready for HUMAN inspection.")
        print("DO NOT PROMOTE AUTOMATICALLY. Candidate promotion requires human review.")
        print("=" * 80)
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
