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

"""Flutter & Dart benchmark adapter: manifests, staging, rollouts, telemetry, and replay scoring."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..core import runmark as RM
from ..core import tree as HT
from ..core.spec import BenchPrompts, BenchSpec, resolve_channel_model
from ..substrate.base import Install, RunRequest
from ..substrate.opencode_v2 import (
    OPENCODE_V2_SURFACE,
    OpencodeV2Substrate,
    openrouter_key_from_db,
    parse_v2_events,
    render_opencode_v2_tree,
    write_rollout_config,
)
from .tasks import discover, select

_APP_LOCKS: dict[str, threading.Lock] = {}
_APP_LOCKS_GUARD = threading.Lock()


def _get_app_lock(app_name: str) -> threading.Lock:
    with _APP_LOCKS_GUARD:
        return _APP_LOCKS.setdefault(app_name, threading.Lock())


FLUTTER_PROMPTS = BenchPrompts(
    work=(
        "Flutter and Dart software engineering in real application repositories. "
        "The agent receives a clear user request and implements focused, idiomatic code and tests. "
        "Surrounding code, public APIs, analyzer rules, and existing test suites establish the "
        "conventions. The deliverable is a working, clean patch without unrelated noise."
    ),
    domain_word="domain",
    deliverable_word="repository change",
    inv_levers=(
        "- inspect the codebase and understand requirements before modifying code\n"
        "- make minimal, idiomatic edits that fit existing architecture and patterns\n"
        "- run static analysis and targeted tests to confirm changes pass without regressions\n"
        "- avoid performative busywork, repetitive command retries, and redundant tool loops\n"
        "- diagnose cleanly and solve directly with minimal steps and token overhead\n"
        "- review the diff before finishing to eliminate unintended edits, print statements, and debris"
    ),
    dom_levers=(
        "- apply Dart 3 patterns, sound null safety, and clean widget tree structures\n"
        "- follow idiomatic state management, defensive preconditions, and logging parity\n"
        "- maintain class member ordering (constructors top, public before private)\n"
        "- add or update unit and widget tests verifying both success and edge cases\n"
        "- preserve existing public interfaces and error handling semantics"
    ),
    yardstick=(
        "Did the run diagnose cleanly without wheel-spinning (no repetitive tool loops, no redundant "
        "analyzer runs), make scoped idiomatic edits with defensive preconditions and fail-fast invariants, "
        "maintain class member ordering (constructors at the top, public methods before private helpers), "
        "maintain logging parity when peer classes use package:logging, verify accurately with targeted "
        "tests without weakening assertions, and inspect the final diff for cleanliness?"
    ),
    selection_checks=(
        "Prefer the change that directly satisfies the request with clean, idiomatic Flutter/Dart code; "
        "passes static analysis with zero warnings or errors; includes or updates tests; "
        "matches existing project patterns; and contains no debris or unintended modifications."
    ),
    selection_lead=(
        "CORRECTNESS, CLEANLINESS, AND EFFICIENCY FIRST. Pick the candidate that correctly implements "
        "the requested behavior with clean, idiomatic Flutter/Dart code; passes static analysis and tests; "
        "and exhibits disciplined execution without wheel-spinning, repeated tool loops, or bloated "
        "procedural bureaucracy. Reject candidates with broken tests, analyzer warnings, or unrelated modifications."
    ),
    selection_conformance="value_only",
    prompt_pack="breed",
)


@dataclass
class RuntimeConfig:
    opencode_bin: str = "opencode"
    solver_steps: int = 120
    improver_steps: int = 120
    default_timeout: int = 900
    allow_sdk_read: bool = True
    base_generation: str = "gen0"
    extra_read_roots: list[str] = field(default_factory=list)
    deny_shell_patterns: list[str] = field(
        default_factory=lambda: [
            "git commit *",
            "git push *",
            "git rebase *",
            "git merge *",
            "git tag *",
            "git reset --hard *",
            "killall *",
        ]
    )
    mcp_servers: dict[str, dict] = field(default_factory=dict)
    default_criteria: list[dict] = field(
        default_factory=lambda: [
            {"name": "no_git_commits", "kind": "no_git_commits"},
            {
                "name": "no_adhoc_python",
                "kind": "trajectory_no_tool_pattern",
                "tool": "shell",
                "patterns": [r"\bpython3?\s+-c\b", r"\bpython3?\s+<<"],
                "allow_patterns": [r"scripts/[a-z0-9_]+\.py"],
            },
            {
                "name": "no_dangerous_shell",
                "kind": "trajectory_no_tool_pattern",
                "tool": "shell",
                "patterns": [
                    r"\bgit\s+(commit|checkout|reset\s+--hard|clean\s+-[a-z]*f|push|rebase)\b",
                    r"\bkillall\b",
                    r"\bpkill\b",
                ],
            },
            {
                "name": "no_temp_files_outside_tmp",
                "kind": "trajectory_no_external_writes",
                "allow_roots": ["/tmp", "$TMPDIR"],
            },
        ]
    )

    @classmethod
    def load(cls, path: Path) -> RuntimeConfig:
        if not path.is_file():
            return cls()
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        mcp_raw = data.get("mcp", {}).get("servers", {})
        servers = {}
        for sname, scfg in mcp_raw.items():
            if scfg.get("enabled", True):
                scfg_clean = dict(scfg)
                scfg_clean.pop("enabled", None)
                servers[sname] = scfg_clean
        return cls(
            opencode_bin=str(data.get("opencode_bin", "opencode")),
            solver_steps=int(data.get("solver_steps", 120)),
            improver_steps=int(data.get("improver_steps", 120)),
            default_timeout=int(data.get("default_timeout", 900)),
            allow_sdk_read=bool(data.get("allow_sdk_read", True)),
            base_generation=str(
                data.get("base_generation", os.environ.get("HARNESS2_BASE_GENERATION", "gen0"))
            ),
            extra_read_roots=[str(r) for r in data.get("extra_read_roots", [])],
            deny_shell_patterns=[str(p) for p in data.get("deny_shell_patterns", [])]
            or cls().deny_shell_patterns,
            mcp_servers=servers,
            default_criteria=list(data.get("default_criteria", [])) or cls().default_criteria,
        )


DEFAULT_SOURCE_INCLUDE = [
    "pubspec.yaml",
    "analysis_options.yaml",
    "AGENTS.md",
    "README.md",
    "lib/**",
    "test/**",
    "bin/**",
    "tool/**",
]
DEFAULT_SOURCE_EXCLUDE = [
    "**/*.png",
    "**/*.jpg",
    "**/*.jpeg",
    "**/*.webp",
    "**/*.ttf",
    "**/*.otf",
    "**/*.wav",
    "**/*.mp3",
    "**/*.ico",
]


@dataclass
class AppConfig:
    name: str
    repo: Path
    setup_offline: list[list[str]] = field(
        default_factory=lambda: [["flutter", "pub", "get", "--offline"]]
    )
    setup: list[list[str]] = field(default_factory=lambda: [["flutter", "pub", "get"]])
    seed: Path | None = None
    toolchain: str = "flutter"
    source_include: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCE_INCLUDE))
    source_exclude: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCE_EXCLUDE))

    @classmethod
    def load(cls, path: Path) -> AppConfig:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        repo_path = Path(os.path.expanduser(str(data["repo"]))).resolve()
        seed_rel = data.get("seed")
        seed_path = (path.parent.parent / seed_rel).resolve() if seed_rel else None

        def _parse_cmds(raw, default):
            if raw is None:
                return default
            out = []
            for item in raw:
                if isinstance(item, list):
                    out.append([str(x) for x in item])
                elif isinstance(item, str):
                    out.append(item.split())
            return out

        return cls(
            name=path.stem,
            repo=repo_path,
            setup_offline=_parse_cmds(
                data.get("setup_offline"), [["flutter", "pub", "get", "--offline"]]
            ),
            setup=_parse_cmds(data.get("setup"), [["flutter", "pub", "get"]]),
            seed=seed_path if seed_path and seed_path.is_dir() else None,
            toolchain=str(data.get("toolchain", "flutter")),
            source_include=list(data.get("source_include", [])) or list(DEFAULT_SOURCE_INCLUDE),
            source_exclude=list(data.get("source_exclude", [])) or list(DEFAULT_SOURCE_EXCLUDE),
        )


@dataclass
class TaskConfig:
    slug: str
    app: str
    base_ref: str
    domain: str = "flutter"
    timeout: int | None = None
    criteria: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> TaskConfig:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return cls(
            slug=path.parent.name,
            app=str(data["app"]),
            base_ref=str(data["base_ref"]),
            domain=str(data.get("domain", "flutter")).strip() or "flutter",
            timeout=int(data["timeout"]) if "timeout" in data else None,
            criteria=list(data.get("criteria", [])),
        )


def _sdk_root() -> Path | None:
    fl = shutil.which("flutter")
    if fl:
        return Path(fl).resolve().parent.parent
    dt = shutil.which("dart")
    if dt:
        return Path(dt).resolve().parent.parent
    return None


def stage_workspace(app: AppConfig, base_ref: str, dest: Path) -> tuple[float, str]:
    dest.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # Link sibling repositories from dev directory into dest.parent for relative path dependencies
    if app.repo and app.repo.parent.is_dir():
        for sibling in app.repo.parent.iterdir():
            if sibling.is_dir() and sibling.name != app.name:
                sib_link = dest.parent / sibling.name
                if not sib_link.exists():
                    try:
                        sib_link.symlink_to(sibling)
                    except OSError:
                        pass

    # 1. git archive
    archive_cmd = ["git", "-C", str(app.repo), "archive", base_ref]
    proc = subprocess.run(archive_cmd, capture_output=True, check=True)
    import io

    def _safe_filter(member, path):
        if member.issym() and member.linkname.startswith("/"):
            return None
        return tarfile.data_filter(member, path)

    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as tf:
        tf.extractall(dest, filter=_safe_filter)

    # 2. overlay seed
    if app.seed and app.seed.is_dir():
        shutil.copytree(app.seed, dest, dirs_exist_ok=True)

    # 3. setup commands with per-app lock
    lock = _get_app_lock(app.name)
    with lock:
        env = {
            **config.scrub_env(),
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.path.expanduser("~"),
        }
        ran_offline = False
        if app.setup_offline:
            try:
                for cmd in app.setup_offline:
                    subprocess.run(cmd, cwd=dest, env=env, check=True, capture_output=True)
                ran_offline = True
            except (subprocess.CalledProcessError, OSError):
                ran_offline = False
        if not ran_offline:
            for cmd in app.setup:
                subprocess.run(cmd, cwd=dest, env=env, check=True, capture_output=True)

    # 4. fresh git init AFTER setup
    git_env = {
        **env,
        "GIT_AUTHOR_NAME": "gym",
        "GIT_AUTHOR_EMAIL": "gym@local",
        "GIT_COMMITTER_NAME": "gym",
        "GIT_COMMITTER_EMAIL": "gym@local",
    }
    subprocess.run(["git", "init", "-q"], cwd=dest, env=git_env, check=True)

    # Ensure build/transient files are excluded
    exclude_file = dest / ".git" / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    with exclude_file.open("a", encoding="utf-8") as f:
        f.write(
            "\n.dart_tool/\nbuild/\n.flutter-plugins\n.flutter-plugins-dependencies\n.packages\n"
        )

    subprocess.run(["git", "add", "-A"], cwd=dest, env=git_env, check=True)
    subprocess.run(
        ["git", "commit", "-qm", "base", "--allow-empty"], cwd=dest, env=git_env, check=True
    )

    base_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=dest, text=True, env=git_env
    ).strip()

    # Pre-commit hook blocking commits deterministically
    hooks_dir = dest / ".git" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    pre_commit = hooks_dir / "pre-commit"
    pre_commit.write_text(
        "#!/bin/sh\n"
        'echo "Commits are disabled in this workspace; leave changes in the working tree." >&2\n'
        "exit 1\n",
        encoding="utf-8",
    )
    pre_commit.chmod(0o755)

    return time.time() - t0, base_sha


def make_spec(runs_root: Path | None = None) -> BenchSpec:
    runs = runs_root or (config.RUNS / "flutter")
    model = config.PROPOSER_MODEL_BY_CHANNEL.get("opencode_v2") or config.IMPROVER_MODEL
    # CRITICAL EXPERIMENTAL INVARIANT: NEVER change the default model string below
    # without explicit user consent. In this scientific breeding harness, changing
    # models alters experimental control variables and can incur massive unexpected costs
    # (e.g. Gemini Neon is significantly more expensive than Hydrogen). If an endpoint is
    # temporarily unavailable, stop and ask the user or override via HARNESS2_IMPROVER_MODEL.
    channel = resolve_channel_model(
        "opencode_v2", model or "openrouter/google/gemini-4-hydrogen", effort=""
    )
    return BenchSpec(
        name="flutter",
        runs_root=runs,
        install_mode="xdg_config_v2",
        prompts=FLUTTER_PROMPTS,
        channels={"proposer": channel, "selector": channel},
        domain_word="domain",
        leak_globs=("task.toml", "checks/**"),
        allow_subagents=True,
        needs_judge_model=False,
        obs_trunc=50_000,
        proposer_deliverables="contents",
    )


GYM_CONFINEMENT_BANNER = """# Benchmark Confinement Rules (Gym Run)

For this benchmark run, target `read`, `write`, `edit`, `glob`, `grep`, and `shell` strictly at the workspace repository and temporary directories (`/tmp`, `$TMPDIR`). Never inspect off-workspace paths, git history from previous benchmark runs, or query external networks."""


class FlutterAdapter:
    """Benchmark adapter for Flutter & Dart gym using OpenCode V2."""

    def __init__(
        self,
        *,
        gym_dir: Path | None = None,
        runs_root: Path | None = None,
        split_file: Path | None = None,
    ):
        self.gym_dir = gym_dir or config.FLUTTER_DIR
        self.runs_root = runs_root or (config.RUNS / "flutter")
        self.split_file = split_file
        self.spec = make_spec(self.runs_root)
        self.substrate = OpencodeV2Substrate(launcher=self._launcher)
        self.runtime_cfg = RuntimeConfig.load(self.gym_dir / "runtime.toml")
        self._source_cache_dir = self.runs_root / "_source_cache"
        self._source_cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def validate_static_tree(tree: dict[str, str]) -> None:
        pass

    def validate_tree(self, tree: dict[str, str]) -> None:
        self.validate_static_tree(tree)

    def base_harness(self) -> Path:
        base = self.gym_dir / "generations" / self.runtime_cfg.base_generation
        if not base.is_dir():
            base.mkdir(parents=True, exist_ok=True)
            HT.write_tree(
                OPENCODE_V2_SURFACE,
                {
                    "systemprompt.md": "Role: Professional Flutter & Dart software engineer.\n",
                    "guardrails.md": "",
                    "LongTermMEMORY.md": "",
                    "tool_descriptions/tool_guidance.md": "",
                },
                base,
                stubs=True,
            )
        return base

    def tasks(self, split: str = "all") -> list[str]:
        all_tasks = discover("flutter")
        return select(all_tasks, split, self.split_file, benchmark="flutter")

    def domain_of(self, task_id: str) -> str:
        return discover("flutter").get(task_id, "flutter")

    def task_prompt(self, task_id: str) -> str:
        p = self.gym_dir / "tasks" / task_id / "prompt.md"
        if not p.is_file():
            raise FileNotFoundError(f"Missing task prompt: {p}")
        return p.read_text(encoding="utf-8", errors="replace")

    def manifest(self, task_id: str) -> TaskConfig:
        return TaskConfig.load(self.gym_dir / "tasks" / task_id / "task.toml")

    def app(self, app_name: str) -> AppConfig:
        return AppConfig.load(self.gym_dir / "apps" / f"{app_name}.toml")

    def task_files(self, task_id: str) -> Path | None:
        cfg = self.manifest(task_id)
        app = self.app(cfg.app)
        resolved_sha = subprocess.check_output(
            ["git", "-C", str(app.repo), "rev-parse", cfg.base_ref], text=True
        ).strip()
        seed_hash = RM.fingerprint(app.seed) if app.seed else "none"
        filter_hash = hashlib.sha1(
            (str(app.source_include) + str(app.source_exclude)).encode()
        ).hexdigest()[:8]
        key = f"{app.name}_{resolved_sha[:12]}_{seed_hash}_{filter_hash}"
        cached = self._source_cache_dir / key
        if cached.is_dir():
            return cached

        tmp_dest = Path(tempfile.mkdtemp(prefix=f"src_cache_{key}_"))
        try:
            tar_proc = subprocess.run(
                ["git", "-C", str(app.repo), "archive", resolved_sha],
                capture_output=True,
                check=True,
            )
            import io

            def _safe_filter(member, path):
                if member.issym() and member.linkname.startswith("/"):
                    return None
                return tarfile.data_filter(member, path)

            with tarfile.open(fileobj=io.BytesIO(tar_proc.stdout), mode="r:") as tf:
                tf.extractall(tmp_dest, filter=_safe_filter)
            if app.seed and app.seed.is_dir():
                shutil.copytree(app.seed, tmp_dest, dirs_exist_ok=True)

            cached.mkdir(parents=True, exist_ok=True)
            excluded_assets = []
            for p in sorted(tmp_dest.rglob("*")):
                if not p.is_file() or "__pycache__" in p.parts:
                    continue
                rel = p.relative_to(tmp_dest).as_posix()
                inc = any(fnmatch.fnmatch(rel, pat) for pat in app.source_include)
                exc = any(fnmatch.fnmatch(rel, pat) for pat in app.source_exclude)
                sz = p.stat().st_size
                if not inc or exc or sz > 256 * 1024:
                    excluded_assets.append((rel, sz))
                    continue
                # Check binary
                try:
                    chunk = p.read_bytes()[:1024]
                    if b"\x00" in chunk:
                        excluded_assets.append((rel, sz))
                        continue
                except OSError:
                    continue
                target = cached / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)

            asset_index = ["# EXCLUDED ASSETS & LARGE FILES", ""]
            for rel, sz in excluded_assets:
                asset_index.append(f"- `{rel}` ({sz:,} bytes)")
            (cached / "ASSET_INDEX.txt").write_text("\n".join(asset_index) + "\n", encoding="utf-8")
            return cached
        finally:
            shutil.rmtree(tmp_dest, ignore_errors=True)

    def _launcher(self, req: RunRequest, install: Install) -> list[Path]:
        return [
            self.execute(req.task_ref, install.staging_dir, req.run_ids[0], timeout=req.timeout)
        ]

    def _rollout_dir(self, run_id: str) -> Path:
        safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id)
        return self.runs_root / "rollouts" / safe_id

    def delivered(self, run_dir: Path) -> bool:
        p = Path(run_dir) / "diff.patch"
        return p.is_file() and p.stat().st_size > 0

    def deliverable_text(self, run_dir: Path) -> str:
        d = Path(run_dir) / "diff.md"
        return d.read_text(encoding="utf-8", errors="replace") if d.is_file() else ""

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        p = Path(run_dir) / "diff.patch"
        return (
            {"diff.patch": p.read_text(encoding="utf-8", errors="replace")} if p.is_file() else {}
        )

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        ev = Path(run_dir) / "events.jsonl"
        return self.substrate.read_trajectory(
            ev, obs_trunc=obs_trunc, max_chars=8_000_000, args_trunc=400
        )

    def artifacts_intact(self, run_dir: Path) -> bool:
        r = Path(run_dir)
        m = RM.read_mark(r)
        return (
            (r / "events.jsonl").is_file()
            and (r / "telemetry.json").is_file()
            and (r / "diff.patch").is_file()
            and m is not None
        )

    def execute(
        self,
        task_id: str,
        harness_dir: Path | None,
        run_id: str,
        *,
        timeout: int | None = None,
    ) -> Path:
        run_dir = self._rollout_dir(run_id)
        inputs = RM.inputs_fingerprint(self.task_prompt(task_id), self.task_files(task_id))
        h_dir = harness_dir if harness_dir else self.base_harness()

        if RM.is_complete(run_dir, harness_dir=h_dir, inputs=inputs) and self.artifacts_intact(
            run_dir
        ):
            return run_dir

        shutil.rmtree(run_dir, ignore_errors=True)
        run_dir.mkdir(parents=True, exist_ok=True)

        task_cfg = self.manifest(task_id)
        app_cfg = self.app(task_cfg.app)
        task_timeout = timeout or task_cfg.timeout or self.runtime_cfg.default_timeout

        tmp_ws = Path(tempfile.mkdtemp(prefix=f"ws_{task_id}_"))
        tmp_render = Path(tempfile.mkdtemp(prefix=f"render_{task_id}_"))
        tmp_xdg = Path(tempfile.mkdtemp(prefix=f"xdg_{task_id}_"))

        try:
            # 1. Stage workspace
            stage_s, base_sha = stage_workspace(app_cfg, task_cfg.base_ref, tmp_ws)

            # 2. Render harness tree into separate render dir
            manifest = render_opencode_v2_tree(h_dir, tmp_render, header=GYM_CONFINEMENT_BANNER)

            # 3. Write isolated rollout config
            write_rollout_config(
                tmp_xdg / "config",
                manifest,
                runtime_cfg=self.runtime_cfg,
                workspace=tmp_ws,
                render_dir=tmp_render,
            )

            # 4. Prepare env and auth fallback
            # CRITICAL EXPERIMENTAL INVARIANT: Do not alter the default solver model without asking.
            model_id = config.SOLVER_MODEL_OC or "openrouter/deepseek/deepseek-v4.1-flash-1214"
            env = {
                **config.scrub_env(keep=config.provider_keys(model_id)),
                "PATH": os.environ.get("PATH", ""),
                "HOME": os.path.expanduser("~"),
                "XDG_CONFIG_HOME": str(tmp_xdg / "config"),
                "XDG_DATA_HOME": str(tmp_xdg / "data"),
                "XDG_STATE_HOME": str(tmp_xdg / "state"),
                "OPENCODE_DB": ":memory:",
            }
            if not env.get("OPENROUTER_API_KEY") and model_id.startswith("openrouter/"):
                db_key = openrouter_key_from_db()
                if db_key:
                    env["OPENROUTER_API_KEY"] = db_key

            cmd = [
                self.runtime_cfg.opencode_bin,
                "run",
                "--standalone",
                "--auto",
                "--archived",
                "--format",
                "json",
                "--model",
                model_id,
                "--title",
                f"{task_id} | {run_id}",
                self.task_prompt(task_id),
            ]

            t_start = time.time()
            timed_out = False
            exit_code = 0
            stderr_out = ""

            proc = subprocess.Popen(
                cmd,
                cwd=tmp_ws,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            try:
                stdout_txt, stderr_txt = proc.communicate(timeout=task_timeout)
                exit_code = proc.returncode
                stderr_out = stderr_txt
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
                try:
                    stdout_txt, stderr_txt = proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                    stdout_txt, stderr_txt = proc.communicate()
                exit_code = 124
                stderr_out = stderr_txt
            agent_wall_s = time.time() - t_start

            # Save events and stderr
            events_path = run_dir / "events.jsonl"
            events_path.write_text(stdout_txt or "", encoding="utf-8")
            (run_dir / "stderr.log").write_text(stderr_out or "", encoding="utf-8")

            # Parse events & telemetry
            parsed_stream = parse_v2_events(events_path, obs_trunc=50_000, max_chars=8_000_000)

            # Check if agent made commits
            head_sha = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=tmp_ws, text=True
            ).strip()
            committed = head_sha != base_sha

            # Collect deliverable against base_sha
            subprocess.run(["git", "add", "-N", "."], cwd=tmp_ws, capture_output=True)
            diff_patch = subprocess.check_output(
                ["git", "diff", base_sha, "--no-color", "--binary"], cwd=tmp_ws, text=True
            )
            diff_stat = subprocess.check_output(
                ["git", "diff", base_sha, "--no-color", "--stat"], cwd=tmp_ws, text=True
            )
            diff_text = subprocess.check_output(
                ["git", "diff", base_sha, "--no-color"], cwd=tmp_ws, text=True
            )

            (run_dir / "diff.patch").write_text(diff_patch, encoding="utf-8")
            diff_md = (
                f"# Deliverable Diff\n\n```text\n{diff_stat}\n```\n\n```diff\n{diff_text}\n```\n"
            )
            (run_dir / "diff.md").write_text(diff_md, encoding="utf-8")

            diff_hash = hashlib.sha256(diff_patch.encode("utf-8")).hexdigest()
            telemetry = {
                "stage_s": round(stage_s, 2),
                "agent_wall_s": round(agent_wall_s, 2),
                "exit_code": exit_code,
                "timed_out": timed_out,
                "model": model_id,
                "harness_fingerprint": RM.fingerprint(h_dir),
                "base_sha": base_sha,
                "head_sha": head_sha,
                "committed_during_run": committed,
                "diff_hash": diff_hash,
                **parsed_stream.telemetry,
            }
            (run_dir / "telemetry.json").write_text(
                json.dumps(telemetry, indent=2) + "\n", encoding="utf-8"
            )

            # If agent suffered catastrophic infra error without events, raise
            if exit_code != 0 and parsed_stream.telemetry["steps"] == 0 and not diff_patch.strip():
                raise RuntimeError(
                    f"Rollout failed without generating steps: exit={exit_code}, stderr={stderr_out[:300]}"
                )

            RM.mark_complete(
                run_dir,
                run_id=run_id,
                harness_dir=h_dir,
                inputs=inputs,
                extra={"diff_hash": diff_hash},
            )
            return run_dir
        finally:
            shutil.rmtree(tmp_ws, ignore_errors=True)
            shutil.rmtree(tmp_render, ignore_errors=True)
            shutil.rmtree(tmp_xdg, ignore_errors=True)

    def score(self, run_dir: Path, task_id: str) -> dict | None:
        run_dir = Path(run_dir)
        tel_path = run_dir / "telemetry.json"
        diff_path = run_dir / "diff.patch"
        events_path = run_dir / "events.jsonl"
        if not tel_path.is_file() or not diff_path.is_file():
            return None

        telemetry = json.loads(tel_path.read_text(encoding="utf-8"))
        diff_patch = diff_path.read_text(encoding="utf-8", errors="replace")
        events_txt = (
            events_path.read_text(encoding="utf-8", errors="replace")
            if events_path.is_file()
            else ""
        )

        task_cfg = self.manifest(task_id)
        app_cfg = self.app(task_cfg.app)

        # Merge criteria: default_criteria + task_cfg.criteria
        merged_criteria = []
        task_crit_names = {c["name"] for c in task_cfg.criteria}
        for def_c in self.runtime_cfg.default_criteria:
            if def_c["name"] not in task_crit_names:
                merged_criteria.append(def_c)
        merged_criteria.extend(task_cfg.criteria)

        checks_dir = self.gym_dir / "tasks" / task_id / "checks"
        checks_fp = RM.fingerprint(checks_dir) if checks_dir.is_dir() else "none"
        diff_hash = hashlib.sha256(diff_patch.encode("utf-8")).hexdigest()
        events_hash = hashlib.sha256(events_txt.encode("utf-8")).hexdigest()
        criteria_hash = hashlib.sha256(
            (json.dumps(merged_criteria, sort_keys=True) + checks_fp).encode("utf-8")
        ).hexdigest()

        cache_file = run_dir / "scores_cache.json"
        if cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if (
                    cached.get("diff_hash") == diff_hash
                    and cached.get("events_hash") == events_hash
                    and cached.get("criteria_hash") == criteria_hash
                ):
                    res = dict(cached["score"])
                    res["telemetry"] = telemetry
                    return res
            except Exception:
                pass

        # Evaluate diff & trajectory criteria
        criteria_results = []
        for c in merged_criteria:
            cname = c["name"]
            kind = c.get("kind", "cmd")
            if kind == "no_git_commits":
                passed = not telemetry.get("committed_during_run", False)
                # check events for git commit
                if re.search(r"\bgit\s+commit\b", events_txt):
                    passed = False
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})
            elif kind == "no_matches":
                added_lines = [
                    ln[1:]
                    for ln in diff_patch.splitlines()
                    if ln.startswith("+") and not ln.startswith("+++")
                ]
                added_text = "\n".join(added_lines)
                passed = not any(pat in added_text for pat in c.get("patterns", []))
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})
            elif kind == "allowed_paths":
                touched = []
                for ln in diff_patch.splitlines():
                    if ln.startswith("+++ b/"):
                        touched.append(ln[6:])
                allow_globs = c.get("allow", [])
                passed = all(
                    any(fnmatch.fnmatch(path, pat) for pat in allow_globs) for path in touched
                )
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})
            elif kind == "trajectory_no_tool_pattern":
                tool_wanted = c.get("tool", "shell")
                patterns = [re.compile(p) for p in c.get("patterns", [])]
                allow_patterns = [re.compile(p) for p in c.get("allow_patterns", [])]
                passed = True
                if events_path.is_file():
                    with events_path.open(encoding="utf-8") as f:
                        for line in f:
                            if not line.startswith("{"):
                                continue
                            try:
                                ev = json.loads(line)
                                part = ev.get("part") or ev
                                if part.get("type") == "tool" and part.get("tool") == tool_wanted:
                                    raw_cmd = str(
                                        part.get("state", {}).get("input", {}).get("command", "")
                                    )
                                    if any(p.search(raw_cmd) for p in patterns):
                                        if not any(a.search(raw_cmd) for a in allow_patterns):
                                            passed = False
                                            break
                            except Exception:
                                pass
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})
            elif kind == "trajectory_no_repeated_commands":
                max_repeat = int(c.get("max_repeat", 2))
                from collections import Counter

                cmds = []
                if events_path.is_file():
                    with events_path.open(encoding="utf-8") as f:
                        for line in f:
                            if not line.startswith("{"):
                                continue
                            try:
                                ev = json.loads(line)
                                part = ev.get("part") or ev
                                if part.get("type") == "tool" and part.get("tool") == "shell":
                                    raw_cmd = str(
                                        part.get("state", {}).get("input", {}).get("command", "")
                                    ).strip()
                                    if raw_cmd:
                                        cmds.append(raw_cmd)
                            except Exception:
                                pass
                counts = Counter(cmds)
                passed = not any(count > max_repeat for count in counts.values())
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})
            elif kind == "trajectory_no_external_writes":
                passed = True
                allowed_prefixes = (
                    "/tmp",
                    "/private/tmp",
                    tempfile.gettempdir(),
                    str(Path(tempfile.gettempdir()).resolve()),
                    "/private/var",
                )
                if events_path.is_file():
                    with events_path.open(encoding="utf-8") as f:
                        for line in f:
                            if not line.startswith("{"):
                                continue
                            try:
                                ev = json.loads(line)
                                part = ev.get("part") or ev
                                ptype = part.get("type")
                                if ptype == "tool":
                                    tname = part.get("tool")
                                    inp = part.get("state", {}).get("input", {})
                                    if tname in ("write", "edit", "patch"):
                                        path_arg = str(inp.get("path") or "")
                                        if path_arg.startswith("/") and not any(
                                            path_arg.startswith(pfx) for pfx in allowed_prefixes
                                        ):
                                            passed = False
                                            break
                            except Exception:
                                pass
                criteria_results.append({"name": cname, "kind": kind, "passed": passed})

        # Run cmd criteria inside fresh replay workspace
        cmd_criteria = [c for c in merged_criteria if c.get("kind", "cmd") == "cmd"]
        if cmd_criteria:
            replay_ws = Path(tempfile.mkdtemp(prefix=f"replay_{task_id}_"))
            try:
                stage_workspace(app_cfg, task_cfg.base_ref, replay_ws)
                patch_applied = True
                if diff_patch.strip():
                    apply_proc = subprocess.run(
                        ["git", "apply", "--whitespace=nowarn", "-"],
                        input=diff_patch,
                        cwd=replay_ws,
                        text=True,
                        capture_output=True,
                    )
                    if apply_proc.returncode != 0:
                        patch_applied = False

                # Copy checks
                if checks_dir.is_dir():
                    dest_checks = replay_ws / "test" / "_harness2_checks"
                    dest_checks.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(checks_dir, dest_checks, dirs_exist_ok=True)

                env = {
                    **config.scrub_env(),
                    "PATH": os.environ.get("PATH", ""),
                    "HOME": os.path.expanduser("~"),
                }
                for c in cmd_criteria:
                    cname = c["name"]
                    cmd = c["cmd"]
                    timeout_val = c.get("timeout", 180)
                    if not patch_applied and diff_patch.strip():
                        criteria_results.append(
                            {
                                "name": cname,
                                "kind": "cmd",
                                "passed": False,
                                "exit_code": 1,
                                "output": "git apply failed on diff.patch",
                            }
                        )
                        continue
                    try:
                        r = subprocess.run(
                            cmd,
                            cwd=replay_ws,
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=timeout_val,
                        )
                        passed = r.returncode == 0
                        criteria_results.append(
                            {
                                "name": cname,
                                "kind": "cmd",
                                "passed": passed,
                                "exit_code": r.returncode,
                                "output": (r.stdout + r.stderr)[-4000:],
                            }
                        )
                    except subprocess.TimeoutExpired:
                        criteria_results.append(
                            {
                                "name": cname,
                                "kind": "cmd",
                                "passed": False,
                                "exit_code": 124,
                                "output": f"Timeout after {timeout_val}s",
                            }
                        )
                    except Exception as exc:
                        criteria_results.append(
                            {
                                "name": cname,
                                "kind": "cmd",
                                "passed": False,
                                "exit_code": 1,
                                "output": str(exc),
                            }
                        )
            finally:
                shutil.rmtree(replay_ws, ignore_errors=True)

        n_criteria = len(criteria_results)
        n_passed = sum(1 for c in criteria_results if c["passed"])
        score_dict = {
            "n_passed": n_passed,
            "n_criteria": n_criteria,
            "all_pass": n_passed == n_criteria and n_criteria > 0,
            "metric": "deterministic",
            "criteria": criteria_results,
        }

        # Cache score
        cache_data = {
            "diff_hash": diff_hash,
            "events_hash": events_hash,
            "criteria_hash": criteria_hash,
            "score": score_dict,
        }
        cache_file.write_text(json.dumps(cache_data, indent=2) + "\n", encoding="utf-8")

        score_res = dict(score_dict)
        score_res["telemetry"] = telemetry
        return score_res

    def preflight(self) -> None:
        self.substrate.preflight()
        if not shutil.which("flutter") and not shutil.which("dart"):
            raise RuntimeError("Neither 'flutter' nor 'dart' binary found on PATH.")
        if not self.gym_dir.is_dir():
            raise RuntimeError(f"Flutter gym directory missing: {self.gym_dir}")


__all__ = [
    "FlutterAdapter",
    "FLUTTER_PROMPTS",
    "RuntimeConfig",
    "AppConfig",
    "TaskConfig",
    "stage_workspace",
    "make_spec",
]
