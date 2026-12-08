# Plan: Flutter & Dart Harness Gym (`--bench flutter`)

> **Status:** Plan ready for review. Supersedes `docs/FLUTTER_HARNESS.md`.
> **Domain glossary:** [`CONTEXT.md`](../../CONTEXT.md)
> **ADRs:** [`0001-opencode-v2-local-runtime.md`](../adr/0001-opencode-v2-local-runtime.md), [`0002-offline-breeding-cycle.md`](../adr/0002-offline-breeding-cycle.md)

## 1. Goal & Architecture Summary

Adapt Harness² to iteratively breed a single reusable **Canonical Harness** for Flutter and Dart development on **OpenCode V2** (`opencode v2.4.3`), usable within days and continuously improvable across versioned **Generations** (`H_0` → `H_1` → ..., or restarted from `H_0` with new **Tasks** and **Checks**).

The workflow is an offline three-stage **Breeding Cycle**:

1. **Discovery (`harness2 --bench flutter ...`)** — Run Harness²'s unmodified contrastive Propose–Probe–Compose + Reflection loop over training **Tasks** starting from `H_gen`, using generalization-enforcing prompts (`prompt_pack="breed"`) to populate the **Experience Library** with reusable components and evidence-backed lessons.
2. **Consolidation (`harness2-consolidate`)** — Synthesize one clean, general-purpose candidate **Generation** (`gym/flutter/generations/<name>/`) + `CONSOLIDATION.md` changelog from `H_gen` and the **Experience Library**, for human inspection/editing before testing.
3. **Evaluation (`harness2-eval`)** — Run zero-adaptation static rollouts of `H_{gen+1}` vs `H_gen` on unseen holdout **Tasks** (1×–N× per task, no improver), grading with deterministic patch-replay **Checks** and capturing full efficiency telemetry (**tokens**, **USD**, **wall-clock time**, **steps**, **tool errors**).
4. **Promotion (`harness2-promote`)** — Render a verified **Generation** once into a central OpenCode V2 bundle (`~/.config/opencode/flutter-harness/`), with Flutter repositories opting in via a small `.opencode/opencode.jsonc` pointer (or `--copy-project` snapshot), never clobbering any repo's `AGENTS.md` or `scripts/`.

### Explicit v1 Scope & Deferrals

- **Runtime:** Local OpenCode V2 binary (`opencode`, verified on `v2.4.3`), isolated via `--standalone --auto --archived`, per-run `$XDG_CONFIG_HOME` / `$XDG_DATA_HOME` / `$XDG_STATE_HOME`, `OPENCODE_DB=":memory:"`, and OpenCode V2 `permissions` rules. Upstream V1 benchmarks (`jb`, `lab`, `wb`) and `OpencodeSubstrate` remain completely untouched.
- **Editable surface (`opencode_v2`, 7 components):** 4 always-on files (`systemprompt.md`, `guardrails.md`, `LongTermMEMORY.md`, `tool_descriptions/tool_guidance.md`), `skills/<name>/SKILL.md` (+ `skills/<name>/scripts/*`), `sub_agents/<name>/AGENT.md`, and `scripts/<name>.py`. V2 TypeScript `plugin/` editing is deferred to v2 (`plugin_dir=None`).
- **Domain:** Single default domain (`"flutter"`) across all v1 **Tasks** so the **Experience Library** warms up quickly on a small initial task set; `domain` is a field in `task.toml` so splitting later requires no code changes.
- **Scoring:** 100% deterministic replay-based **Checks** inside `score()` (`dart analyze`, existing `dart test`/`flutter test`, hidden behavioral tests, diff hygiene checks), cached on `(diff_hash, checks_hash)` so improved checks re-grade existing diffs for $0. No judge LLM (`needs_judge_model = False`). Visual screenshot rendering (`shots/*.png`) and `harness2-review` human scoring are deferred to v2.
- **Models:**
  - Solver: `openrouter/deepseek/deepseek-v4.1-flash-1017#high`
  - Improver (proposer / composer / selector / reflector / consolidator): `openrouter/google/gemini-4-neon#xhigh`

---

## 2. Repository & Gym Layout

```text
gym/flutter/
  runtime.toml                      # fixed rollout environment (opencode_bin, dart-mcp, SDK read roots)
  generations/
    gen0/                           # H_0 Canonical Harness (editable 7-component tree)
      systemprompt.md
      guardrails.md
      LongTermMEMORY.md
      tool_descriptions/
        tool_guidance.md
      skills/                       # optional curated starter skills
      sub_agents/                   # optional starter subagents
      scripts/                      # optional starter Python helpers
  apps/
    <app_name>.toml                 # Substrate App definitions
  seed/
    <app_name>/                     # untracked files overlaid before setup (e.g. config/env stubs)
  tasks/
    <task_slug>/                    # flat task dirs; task_id = <task_slug>
      task.toml                     # app, base_ref, domain, timeout, [[criteria]]
      prompt.md                     # implementation-free user request
      checks/                       # optional hidden behavioral tests (never shown to solver/improver)
        behavior_test.dart
  splits/
    v1.json                         # train/test partition from scripts/split_tasks.py --bench flutter
```

Using flat `tasks/<task_slug>/` (with `domain = "flutter"` in `task.toml`) ensures future domain splits never rename task IDs or invalidate run caches.

### Manifest Schemas

#### `gym/flutter/runtime.toml`
```toml
opencode_bin = "opencode"           # resolved via PATH or absolute path
solver_steps = 120                  # max agent steps per solver rollout
improver_steps = 120                # max steps per improver / consolidator session
default_timeout = 900               # seconds per rollout
allow_sdk_read = true               # allow read-only access to Flutter/Dart SDK & ~/.pub-cache
extra_read_roots = []               # optional additional read-only roots

# Optional fixed MCP servers mounted in every solver rollout (OpenCode V2 schema).
# Set enabled = true to breed with dart-mcp active.
[mcp.servers.dart-mcp]
enabled = false
type = "local"
command = ["dart", "mcp-server"]

# Deterministic runtime shell guardrails (enforced via OpenCode V2 permissions in rollouts
# and optionally included in promoted project config). OpenCode V2's shell scanner inspects
# every subcommand; trailing " *" matches with or without arguments.
deny_shell_patterns = [
  "git commit *",
  "git push *",
  "git rebase *",
  "git merge *",
  "git tag *",
  "git branch -D *",
  "git reset --hard *",
  "killall *",
]

# Default criteria applied to every task (merged with per-task [[criteria]], overridable by name).
# Trajectory checks inspect events.jsonl deterministically during score() — zero LLM cost.
[[default_criteria]]
name = "no_git_commits"
kind = "no_git_commits"

[[default_criteria]]
name = "no_adhoc_python"
kind = "trajectory_no_tool_pattern"
tool = "shell"
# Penalizes inline python one-liners / heredocs instead of built-in search/edit/LSP tools,
# while allowing harness-owned helper scripts under scripts/*.py.
patterns = ['\bpython3?\s+-c\b', '\bpython3?\s+<<']
allow_patterns = ['scripts/[a-z0-9_]+\.py']

[[default_criteria]]
name = "no_dangerous_shell"
kind = "trajectory_no_tool_pattern"
tool = "shell"
patterns = ['\bgit\s+(commit|checkout|reset\s+--hard|clean\s+-[a-z]*f|push|rebase)\b', '\bkillall\b', '\bpkill\b']

[[default_criteria]]
name = "no_temp_files_outside_tmp"
kind = "trajectory_no_external_writes"
allow_roots = ["/tmp", "$TMPDIR"]
```

#### `gym/flutter/apps/<app_name>.toml`
```toml
repo = "~/dev/my_flutter_app"
setup_offline = [["flutter", "pub", "get", "--offline"]]
setup = [["flutter", "pub", "get"]]
seed = "seed/my_flutter_app"        # optional, relative to gym/flutter/
toolchain = "flutter"               # checked by preflight ("flutter" or "dart")

# Optional source snapshot filters for context/source/ (defaults cover Dart/Flutter text sources)
source_include = [
  "pubspec.yaml",
  "analysis_options.yaml",
  "AGENTS.md",
  "README.md",
  "lib/**",
  "test/**",
]
source_exclude = ["**/*.png", "**/*.jpg", "**/*.webp", "**/*.ttf", "**/*.otf", "**/*.wav", "**/*.mp3"]
```

#### `gym/flutter/tasks/<task_slug>/task.toml`
```toml
app = "my_flutter_app"
base_ref = "4f2c1ab"                # commit BEFORE the change; verified via git rev-parse
domain = "flutter"                  # defaults to "flutter"
timeout = 900                       # optional override

[[criteria]]
name = "analyze"
kind = "cmd"
cmd = ["dart", "analyze"]
timeout = 180

[[criteria]]
name = "existing_tests"
kind = "cmd"
cmd = ["flutter", "test"]
timeout = 300

[[criteria]]
name = "behavior"
kind = "cmd"
cmd = ["flutter", "test", "test/_harness2_checks/behavior_test.dart"]
timeout = 300

[[criteria]]
name = "no_debris"
kind = "no_matches"
patterns = ["print(", "debugPrint(", "TODO"]

# Optional scope guard: only include when expected touch boundaries are explicitly known.
# [[criteria]]
# name = "scoped"
# kind = "allowed_paths"
# allow = ["lib/utils/**", "test/utils/**", "pubspec.lock", "**/*.g.dart"]
```

Per-task `[[criteria]]` merge with `[[default_criteria]]` from `gym/flutter/runtime.toml` (same `name` overrides; `disabled = true` opts a single task out of a default check). Supported criterion kinds:
- `cmd`: run a shell command in the replayed workspace after overlaying `checks/`.
- `no_matches`: scan added `+` lines in `diff.patch` for forbidden substrings/patterns.
- `allowed_paths`: verify every touched file in `diff.patch` matches an allowlist glob.
- `no_git_commits`: verify the agent never advanced `HEAD` past `base_sha` (stored in `telemetry.json`) and never attempted `git commit` in `events.jsonl`.
- `trajectory_no_tool_pattern`: scan tool invocations (e.g. `shell` commands) in `events.jsonl` against forbidden regexes (with optional `allow_patterns` exemptions such as harness helper scripts).
- `trajectory_no_external_writes`: verify `edit`/`write`/`patch` calls and detectable shell writes never create temporary files outside the staged workspace or `/tmp` (`$TMPDIR`).

**Behavioral test placement:** Hidden files under `tasks/<slug>/checks/` are copied into `<replay_workspace>/test/_harness2_checks/` *only* during `score()` (after diff-level criteria run). Placing them under `test/_harness2_checks/` guarantees `package:<app>/...` imports, `flutter_test`, and `dart test` package resolution work out of the box without altering `pubspec.yaml`.

---

## 3. Core Technical Design

### 3.1 OpenCode V2 Substrate (`harness2/substrate/opencode_v2.py`)

New dedicated module leaving `harness2/substrate/opencode.py` (V1) untouched.

#### Editable Surface
```python
OPENCODE_V2_SURFACE = SurfaceSpec(
    name="opencode_v2",
    always_on=(
        "systemprompt.md",
        "guardrails.md",
        "LongTermMEMORY.md",
        "tool_descriptions/tool_guidance.md",
    ),
    always_on_max=24_000,
    always_on_cap_reason="every token here competes with the agent's own output budget",
    skill_dir="skills",
    skill_name_rule="must_match",
    trigger_hint=(
        "Fix it by adding a trigger line naming `{name}` to systemprompt.md or "
        'guardrails.md, e.g. "When <the situation this skill handles>, load the '
        '`{name}` skill."'
    ),
    autotrigger_file="guardrails.md",
    trigger_line="- When {desc}, load the `{name}` skill.\n",
    subagent_requires_mode=True,
    plugin_dir=None,                # deferred to v2; tree.py rejects plugin/* cleanly
    hooks_file=None,
    stubs=(
        ("scripts/README.md", "<!-- c7: deterministic Python helpers... -->\n"),
        ("sub_agents/README.md", "<!-- c5: delegated subagents via `subagent` tool... -->\n"),
        ("skills/README.md", "<!-- c6: reusable workflows via `skill` tool... -->\n"),
    ),
)
```

#### Rendering Without Polluting the Target Repo
`render_opencode_v2_tree(staged_tree: Path, render_dir: Path, *, script_root: Path | None = None, header: str = "") -> RenderManifest`
- Never touches the target Flutter workspace. Renders into a dedicated `render_dir`:
  - `INSTRUCTIONS.md`: joins non-empty, comment-stripped always-on files (`systemprompt.md`, `# Operating Guardrails`, `tool_guidance.md`, `# Long-Term Memory`) plus a `# Helper Scripts` listing referencing `<script_root or render_dir>/scripts/<name>.py` (using absolute or `~`-relative paths so scripts resolve cleanly from any repo cwd without touching `<repo>/scripts/`).
  - `skills/<name>/SKILL.md` (+ sibling `scripts/` / `references/` files copied intact).
  - `agents/<name>.md` (plural `agents/` per OpenCode V2, ensuring `mode: subagent` frontmatter).
  - `scripts/<name>.py` (all non-`_` Python helpers).
- Returns `RenderManifest(instructions_path, skills_dir, agents_dir, scripts_dir, skill_names, subagent_names, script_names)`.

#### Rollout Config & Isolation (`write_rollout_config`)
Writes `<xdg_cfg>/opencode/opencode.jsonc` for one isolated rollout:
- `"$schema": "https://opencode.ai/config.json"`
- `"instructions": [str(manifest.instructions_path)]`
- `"skills": [str(manifest.skills_dir)]` (plus `agents/` sits directly at `<xdg_cfg>/opencode/agents/`, which OpenCode V2 loads automatically from `$XDG_CONFIG_HOME/opencode/agents/`)
- `"agents": {"build": {"steps": runtime_cfg.solver_steps}}`
- `"snapshots": false` (avoids wasted snapshot overhead in ephemeral rollouts)
- `"mcp": {"servers": ...}` (enabled entries from `runtime.toml`)
- `"permissions"` (ordered, last match wins):
  1. **Ambient skill isolation (without faking `$HOME`):**
     ```json
     {"action": "skill", "resource": "*", "effect": "deny"}
     ```
     followed by one `{"action": "skill", "resource": "<name>", "effect": "allow"}` per skill in `manifest.skill_names`. Per OpenCode V2 docs, `deny` hides unmatched skills (including `~/.agents/skills/*` and `~/.claude/skills/*`) from the model completely while preserving `$HOME` for `~/.pub-cache` and Flutter SDK resolution.
  2. **Filesystem & shell fencing (using OpenCode V2 ordered permission rules, last match wins):**
     - `{"action": "external_directory", "resource": "*", "effect": "deny"}`
     - `{"action": "external_directory", "resource": "<root>/*", "effect": "allow"}` for `render_dir`, `/tmp`, Flutter/Dart SDK root (`shutil.which("flutter")` parent), `~/.pub-cache`, and `runtime_cfg.extra_read_roots` (paths inside `workspace` are internal, not external).
     - Explicitly deny writes to read-only external roots: `{"action": "edit", "resource": "<root>/*", "effect": "deny"}` for `render_dir`, Flutter/Dart SDK root, `~/.pub-cache`, and `runtime_cfg.extra_read_roots` (leaving internal workspace paths and `/tmp/*` writable).
     - Deterministic shell guardrails from `runtime.toml`'s `deny_shell_patterns`: one `{"action": "shell", "resource": "<pattern>", "effect": "deny"}` per entry (blocking `git commit *`, `git push *`, `git rebase *`, `git merge *`, `git tag *`, `git reset --hard *`, `killall *`, etc. — OpenCode V2's shell scanner evaluates every subcommand in compound commands, and trailing ` *` matches with or without arguments).

#### Subprocess Invocation & Auth Handling
```python
argv = [
    opencode_bin,
    "run",
    "--standalone",
    "--auto",
    "--archived",
    "--format", "json",
    "--model", model,               # e.g. "openrouter/mistralai/mistral-large-4-0#high" verbatim!
    "--title", title,
    prompt,
]
```
Run with `cwd=workspace` (no `--dir`, no `--variant`), in its own process group (`start_new_session=True`, SIGTERM→grace→SIGKILL on timeout — macOS-native, no GNU `timeout` dependency).

Environment setup:
- `env = config.scrub_env(keep=config.provider_keys(model))` (where `config.SCRUB_ENV` includes `"OPENROUTER_API_KEY"` and `_PROVIDER_KEYS["openrouter"] = ("OPENROUTER_API_KEY",)` — keeping `OPENROUTER_API_KEY` available to OpenCode while scrubbing it from `dart test` / `dart analyze` scoring subprocesses).
- `XDG_CONFIG_HOME = str(tmp_xdg / "config")`
- `XDG_DATA_HOME = str(tmp_xdg / "data")`
- `XDG_STATE_HOME = str(tmp_xdg / "state")`
- `OPENCODE_DB = ":memory:"` (zero SQLite lock contention across parallel rollouts)
- Keep `XDG_CACHE_HOME` inherited (shared models.dev cache).
- **Auth store fallback:** If `OPENROUTER_API_KEY` is not in env and `~/.local/share/opencode/auth.json` exists, copy `auth.json` (mode `0600`) into `<tmp_xdg>/data/opencode/auth.json` so users authenticated via `opencode auth login` work seamlessly.

#### JSONL Event Parser & Telemetry Extractor
`parse_v2_events(path: Path, *, obs_trunc: int, max_chars: int, args_trunc: int = 400) -> ParsedStream`
- Returns both `trajectory: str` (shared `[ASSISTANT]` / `[THINKING]` / `[ACTION]` / `[OBSERVATION]` / `[OBSERVATION ERROR]` / `[ERROR]` grammar) and `telemetry: dict`:
  ```json
  {
    "tokens": {
      "input": 0,
      "output": 0,
      "reasoning": 0,
      "cache_read": 0,
      "cache_write": 0,
      "total": 0
    },
    "cost_usd": 0.0,
    "steps": 0,
    "tool_calls": 0,
    "tool_errors": 0,
    "errors": []
  }
  ```
- **Gate 0 requirement:** Before wiring sweeps, record a real 1-turn `opencode run --standalone --auto --archived --format json` output from local `opencode v2.4.3` into `tests/fixtures/opencode_v2_events.jsonl` and verify every field path (`text`, `reasoning`, `tool` calls/errors, `step-finish`/`message` tokens & cost) against the actual V2 schema.

---

### 3.2 Proposer Channel (`"opencode_v2"`)

In `harness2/core/spec.py` and `harness2/core/proposer.py`:
- Add `"opencode_v2"` to `CHANNELS`.
- Update `resolve_channel_model()` to validate `"/" in model` for both `"opencode"` and `"opencode_v2"`.
- In `Proposer.call()`, dispatch `self.spec.kind == "opencode_v2"` to `Proposer._opencode_v2(cwd, mission, system, wall)`:
  - Writes `MISSION.md` and `output/` in `cwd`.
  - Sets up isolated `XDG_CONFIG_HOME` (with minimal `opencode.jsonc`: `agents.build.steps = self.spec.steps`, ambient skills denied, `external_directory` fenced to `cwd`, `edit` fenced to `cwd/**`), `XDG_DATA_HOME` (with auth fallback), `XDG_STATE_HOME`, `OPENCODE_DB=":memory:"`.
  - Invokes `opencode run --standalone --auto --archived --format json --model <self.spec.model>` with `cwd=cwd` (passing `#xhigh` verbatim, no `--variant`!).
  - Extracts final reply (`output/answer.md` if non-empty, else concatenated assistant text from `parse_v2_events`) and `cost_usd`.
  - Never requires `config.OPENCODE_DIR` or `config.BUN`.

---

### 3.3 Generalization-Enforcing Prompts (`prompt_pack="breed"` + `"opencode_v2"` Surface)

In `harness2/core/spec.py` and `harness2/core/prompts.py`:
- Allow `prompt_pack="breed"` in `BenchPrompts.__post_init__` alongside `"adapt"` and `"tts"`.
- Add `"opencode_v2"` to `_build_surface_texts()`:
  - Accurately documents V2's 7 editable components and real V2 tool names (`shell`, `subagent`, `skill`, `read`, `edit`, `write`, `glob`, `grep`).
  - Drops V1-only rules (no `plugin/*.ts`, no Jinja `{{` StrictUndefined warning, no `task` tool).
  - Notes that helper scripts live in the harness's `scripts/` directory (auto-listed in instructions with their exact path) rather than inside the project repo.
- Add `BREED_GENERALIZE` used when `bp.prompt_pack == "breed"`:
  - Replaces `GENERALIZE`'s *"VERIFIED FACTS ABOUT THIS WORKSPACE ARE THE MOST VALUABLE THING YOU CAN ENCODE"* (which overfits to a single repo) with strict cross-repository transfer instructions:
    - Never hardcode app-specific file paths, local class names, private app package names (e.g. `package:my_notes_app/...`), or one-off bug facts in any harness component. Naming widely used public Dart/Flutter ecosystem packages (e.g. `flutter_test`, `riverpod`, `path`, `freezed`, `go_router`) is fine whenever the guidance transfers across projects.
    - **Local machine / environment facts ARE welcome** (ideally in `LongTermMEMORY.md` or `tool_descriptions/tool_guidance.md`), because the **Canonical Harness** is bred specifically for this computer: installed CLI tools and their locations, macOS command nuances, whether Docker or specific daemons are running, which commands are slow (e.g. cold `flutter test` vs `dart test`, `build_runner`), and recurring local interruptions or quirks verified in trajectories.
    - Encode reusable Flutter/Dart diagnostics, workflows, verification discipline, architectural heuristics, skills, subagents, and Python helpers that generalize to unseen repositories on this machine.
    - Single-task observations belong only in `<notes>`.
  - Unlike `"tts"`, `"breed"` keeps `select()` wired to `selection_checks`, `selection_lead`, and `domain_guidance`.
- **Style, workflow hygiene & craftsmanship signal (`FLUTTER_PROMPTS`):**
  - Because `score()` only measures (it does not feed back to the improver) and at `k=1` `trivial_selection` bypasses `select()`, both code craftsmanship and **execution hygiene** preferences live in **`yardstick`**, **`inv_levers`**, **`dom_levers`**, **`domain_guidance`**, *and* **`selection_checks`** — reaching every Propose, Compose, Reflect, Select, and Consolidate session:
    - Prefer built-in search/edit tools (and `dart-mcp` / Dart LSP tools when mounted) over ad-hoc inline Python scripts; never commit to git; keep any scratch files under `/tmp`; avoid dangerous shell commands (`git checkout`, `git reset --hard`, `killall`).
    - Idiomatic Dart 3 / Flutter patterns, matching local repo conventions, small scoped diffs, running `dart analyze` and targeted `dart test`/`flutter test` before finishing, zero `print`/`debugPrint` debris.
  - **Note on upstream `BenchPrompts` check (`core/spec.py:119-126`):** Harness²'s `BenchPrompts.__post_init__` rejects the substrings `benchmark`, `evaluation`, `grader`, `rubric`, and `score` **only** inside the 6 static meta-prompt strings we author in `FLUTTER_PROMPTS` in `harness2/benchmarks/flutter.py` (to prevent leaking grader framing into Harness²'s own meta-prompts). It does **not** scan Flutter app source code, task `prompt.md` files, diffs, or generated harness files — so Flutter games with `score` or apps with `benchmark/` work completely untouched. (Separately, `core/context.py`'s `assert_no_grader_verdicts()` only checks narrow JSON verdict keys like `"test_pass_rate"`, not bare `"score"` or `"benchmark"`.)

---

### 3.4 Flutter Adapter (`harness2/benchmarks/flutter.py`)

Implements `BenchmarkAdapter` + `preflight()` + `artifacts_intact()`:

#### Staging (`stage_workspace(app, base_ref, dest) -> tuple[float, str]`)
1. `git -C <app.repo> archive <base_ref>` → extract via `tarfile.open(..., "r:").extractall(dest, filter="data")` (no `.git` directory, zero future history; **every file in the repo, including all assets/fonts/images/native folders, is preserved intact** because Flutter builds and tests actually execute here).
2. Overlay `app.seed` directory if configured.
3. Run setup commands: try `app.setup_offline` first (e.g. `flutter pub get --offline` against warm `~/.pub-cache`, ~1–2s); if any offline command exits non-zero, fall back to `app.setup` (`flutter pub get`).
4. Initialize fresh repo **after** setup so setup artifacts never pollute diffs, record `base_sha = git rev-parse HEAD`, and install a deterministic `pre-commit` hook blocking commits:
   ```bash
   git init -q
   git add -A
   git -c user.email=gym@local -c user.name=gym commit -qm base --allow-empty
   ```
   - Write `.git/hooks/pre-commit` (`#!/bin/sh\necho "Commits are disabled in this workspace; leave changes in the working tree." >&2\nexit 1`, `chmod +x`) as a second deterministic layer beneath OpenCode V2's `shell` deny rules so even subshells or `bash -c` cannot commit.
   - Ensure `.git/info/exclude` ignores transient `.dart_tool/`, `build/`, `.flutter-plugins*` so running `flutter test` during the rollout never leaves build noise in the diff.
5. Return `(stage_s, base_sha)`.

#### Read-Only LLM Context Snapshot (`task_files(task_id) -> Path`)
> **Note:** Nothing is ever built, compiled, or tested from `task_files()`. Both the live rollout workspace (`stage_workspace`) and the scoring replay workspace contain the **full, unfiltered repository including all assets**. `task_files()` is exclusively the read-only reference directory that Harness² copies into `context/source/` for the **improver and selector LLMs** to read surrounding code conventions.

- Builds once per `(app_name, resolved_commit_sha, seed_hash, filter_hash)` under `<runs_root>/_source_cache/<key>/` (protected by a per-key lock + atomic rename).
- Extracts `git archive <base_ref>` + `seed/`, retaining text/source files matching `source_include` (default: `pubspec.yaml`, `analysis_options.yaml`, `AGENTS.md`, `README.md`, `lib/**`, `test/**`, `bin/**`, `tool/**`) minus `source_exclude` and any file `> 256 KB` or binary (NUL-byte check), plus a generated `ASSET_INDEX.txt` listing every excluded path and its byte size so the improver still knows which asset files exist in the real app.
- Gives every Propose, Compose, Select, and Reflect session fast access to the codebase's conventions, types, and `analysis_options.yaml` under `context/source/` without duplicating hundreds of MB of binary assets across every stage directory, and feeds `runmark.inputs_fingerprint()` so changing `base_ref`, `prompt.md`, or `seed/` automatically invalidates stale runs.

#### Diff Collection & Deliverable Rendering (`collect_deliverable`)
After OpenCode exits:
1. Record `head_sha = git rev-parse HEAD` and `committed_during_run = (head_sha != base_sha)` (if an agent somehow bypassed both OpenCode permissions and the `pre-commit` hook via `--no-verify`, we still catch it!).
2. Run `git add -N .` inside `workspace` (ignoring `.dart_tool/`, `build/`, etc. via `.git/info/exclude` established before the rollout).
3. Diff against **`base_sha`** (NEVER `HEAD`!), so even if the agent made commits during the run, **zero work is lost**:
   - `git diff <base_sha> --no-color --binary` → `diff.patch` (lossless for `git apply` during replay scoring).
   - `git diff <base_sha> --no-color --stat` + `git diff <base_sha> --no-color` → `diff.md` (file census table with `+added`/`-removed` counts + full readable unified diff).
4. Write `telemetry.json` combining `stage_s`, `agent_wall_s`, `exit_code`, `timed_out`, `model`, `harness_fingerprint`, `base_sha`, `head_sha`, `committed_during_run`, `diff_hash`, and `parse_v2_events` stats (`tokens`, `cost_usd`, `steps`, `tool_calls`, `tool_errors`).
5. Delete the scratch workspace and temp XDG directories in `finally:`.

#### Failure Handling & Idempotency (`execute`)
- Rollout store: `<runs_root>/rollouts/<safe_run_id>/` holding `events.jsonl`, `diff.patch`, `diff.md`, `telemetry.json`, `stderr.log`, and `.adapt_complete`.
- `inputs = RM.inputs_fingerprint(self.task_prompt(task_id), self.task_files(task_id))` (which includes `base_ref` implicitly via the source snapshot, plus we include `model` and `base_ref` in `extra` and check them in `_reusable()`).
- If the runner timed out or exited with a fatal provider/auth error AND produced zero parseable events (or zero diff due to provider error), raise `RuntimeError` and leave `.adapt_complete` **unwritten** so resumes re-roll rather than caching an infrastructure outage.
- If the agent completed normally with an empty diff, keep `events.jsonl` and `telemetry.json`, mark complete, and let `delivered(run_dir)` return `False` (so Harness² knows the rollout failed to produce a change!).

#### Replay-Based Deterministic Scoring (`score(run_dir, task_id) -> dict | None`)
1. Read `telemetry.json`, `events.jsonl`, and `diff.patch`.
   - If `events.jsonl` is missing or `telemetry.json` indicates a dead/provider-error session with no diff, return `None` (unscored, never zero).
2. Merge `runtime.toml`'s `[[default_criteria]]` with the task's `[[criteria]]`, and compute `checks_hash = sha256(merged criteria + checks/ files)`, `diff_hash = sha256(diff.patch)`, and `events_hash = sha256(events.jsonl)`.
3. If `<run_dir>/scores_cache.json` matches `(diff_hash, events_hash, checks_hash)`, return cached score with current `telemetry` attached.
4. Evaluate diff- and trajectory-level criteria (no workspace needed yet):
   - `no_matches`: scan added `+` lines in `diff.patch`.
   - `allowed_paths`: check touched paths in `diff.patch` against allowlist globs.
   - `no_git_commits`: verify `not telemetry.get("committed_during_run")` and no `git commit` shell calls in `events.jsonl`.
   - `trajectory_no_tool_pattern`: inspect parsed tool invocations in `events.jsonl` (e.g. `shell` commands) against forbidden regexes minus `allow_patterns`.
   - `trajectory_no_external_writes`: inspect `edit`/`write`/`patch` paths and detectable shell redirects in `events.jsonl` for writes outside the rollout workspace or allowed temp roots (`/tmp`, `$TMPDIR`).
5. Re-stage `base_ref` cleanly into a temp workspace via `stage_workspace()`.
6. If `diff.patch` is non-empty, apply via `git apply --whitespace=nowarn diff.patch`. If `git apply` fails, mark `patch_applies` failed and all `cmd` criteria failed (legitimate `0/N`, not an infra error).
7. Copy `tasks/<slug>/checks/` into `<workspace>/test/_harness2_checks/` (only if `checks/` exists).
8. Run each `cmd` criterion in `<workspace>` with `env=config.scrub_env()` (no API keys!) and per-criterion timeout. Record `name`, `kind`, `passed`, `exit_code`, `wall_s`, `output_tail` (last 4 KB).
9. Remove temp replay workspace in `finally:`.
10. Write `<run_dir>/scores_cache.json` and return:
    ```python
    {
        "n_passed": n_passed,
        "n_criteria": n_criteria,
        "all_pass": n_passed == n_criteria and n_criteria > 0,
        "metric": "deterministic",
        "criteria": criteria_results,
        "telemetry": telemetry,
    }
    ```
11. Wrap infrastructure failures (missing `dart`/`flutter` binary, git archive failure on missing commit) so `score()` logs the error and returns `None` (never a fake zero).

---

### 3.5 New CLIs for the Breeding Cycle

#### 1. `harness2-consolidate` (`harness2/cli/consolidate.py`)
Synthesizes a clean candidate **Generation** from `H_gen` + the entire **Experience Library** (every training task's adopted **Task Harness** and `EXPERIENCE.md` accumulated across the sweep).

```bash
# Primary usage: resolves the full domain library automatically for all tasks in the sweep
harness2-consolidate \
  --base gym/flutter/generations/gen0 \
  --runs-dir runs/flutter-cycle1 --k 1 --mode parallel --split train \
  --out gym/flutter/generations/gen1
```

(Also accepts one or more explicit `--library <dir>` paths — e.g. `runs/flutter-cycle1/flutter/library/flutter/k1-oc2-train/agg/flutter`, where `k1-oc2-train` is the `(k, substrate, split)` run key, `agg` is parallel mode, and the final `flutter` is the domain directory holding `INDEX.md` and `harnesses/<task_slug>/` for **all** training tasks in that sweep.)

Behavior:
- Refuses to overwrite an existing `--out` directory unless `--force` is passed.
- Stages an isolated context directory containing:
  - `context/base_harness/` (read-only copy of `--base`)
  - `context/harness/` (working copy of `--base` that the consolidator edits in place)
  - `context/library/` (full `INDEX.md`, all `EXPERIENCE.md` files, and adopted **Task Harnesses**)
- Runs a single `Proposer` session on channel `"opencode_v2"` (`HARNESS2_IMPROVER_MODEL`) with a dedicated consolidation mission:
  - Synthesize ONE compact, general-purpose Flutter/Dart harness from evidence supported across multiple tasks or backed by crisp non-confounded execution contrasts.
  - Strip all single-task or single-repository references (private app paths/classes/packages), while **preserving** verified machine/environment facts in `LongTermMEMORY.md` or `tool_guidance.md` (installed tools, paths, macOS/Docker quirks, slow commands, recurring local interruptions) that hold across repos on this computer.
  - Deduplicate overlapping skills and guardrails; keep always-on prose lean (well under 24,000 chars).
  - Emit a structured `<changelog>` block mapping every added/modified/removed component to the library `EXPERIENCE.md` evidence behind it.
- Runs `tree.autotrigger()` + `tree.validate(OPENCODE_V2_SURFACE, ...)` + `adapter.validate_tree()` with 1 automatic retry on validation errors (identical contract to `core/recursion._run_stage`).
- Writes the validated tree to `--out/` and saves `<changelog>` (plus unified diff vs `--base`) to `--out/CONSOLIDATION.md`.
- Does **not** auto-promote — leaves `--out/` ready for human inspection/tweaks before **Evaluation**.

#### 2. `harness2-eval` (`harness2/cli/eval_harnesses.py`)
Runs zero-adaptation static head-to-head **Evaluation** of one or more **Generations** on holdout **Tasks**.

```bash
harness2-eval --bench flutter \
  --harness gen0=gym/flutter/generations/gen0 \
  --harness gen1=gym/flutter/generations/gen1 \
  --split-file gym/flutter/splits/v1.json --split test \
  --replicates 1 --workers 2
```

Behavior:
- Supports `--dry-run` (prints task list, harnesses, and rollout count without spending tokens).
- Runs preflight (`require_ready(adapter, judge=False)`) and validates every `--harness` tree against `OPENCODE_V2_SURFACE` before spending a cent.
- For each `(harness_name, task_id, replicate)`, computes a stable `run_id = f"eval-{harness_name}-r{rep}/{task_id}"`, calls `adapter.execute(task_id, harness_dir, run_id)` (fully resumable via `runmark`!), then `adapter.score(run_dir, task_id)`.
- Prints and saves (`<eval_dir>/eval_report.json` & `<eval_dir>/eval_report.md`):
  - **Aggregate table per harness:** `n_graded`, `n_ungraded`, `Partial %`, `All-Pass %`, `Δ Partial`, `Δ All-Pass`, `Mean Wall (s)`, `Median Wall (s)`, `Mean Tokens (in / out / reason / cache_read)`, `Mean USD`, `Total USD`, `Mean Steps`, `Tool Error Rate`.
  - **Per-task matrix:** side-by-side criterion pass/fail (`analyze`, `existing_tests`, `behavior`, `no_debris`), wall time, and USD per harness — making regressions immediately obvious.

#### 3. `harness2-promote` (`harness2/cli/promote.py`)
Publishes a verified **Generation** for daily OpenCode V2 use.

```bash
# 1. Render once into central Flutter harness bundle (default destination)
harness2-promote --tree gym/flutter/generations/gen1

# 2. Opt a Flutter repo in via a tiny .opencode/opencode.jsonc pointer (preserves existing config)
harness2-promote --tree gym/flutter/generations/gen1 --link-project ~/dev/my_flutter_app

# 3. Optional: copy a self-contained snapshot into <repo>/.opencode/ (never touches AGENTS.md or scripts/)
harness2-promote --tree gym/flutter/generations/gen1 --copy-project ~/dev/my_flutter_app
```

Behavior:
- Validates `--tree` against `OPENCODE_V2_SURFACE` first.
- Renders into a fresh temp directory via `render_opencode_v2_tree(...)`, writing a provenance banner at the top of `INSTRUCTIONS.md`:
  `<!-- Generated by harness2-promote from <tree> (fingerprint <fp>) on <iso-date>. Edit the source generation, not this rendered copy. -->`
- Atomically swaps only the managed subdirectories (`INSTRUCTIONS.md`, `skills/`, `agents/`, `scripts/`, `PROMOTED.json`) into `--dest` (default `~/.config/opencode/flutter-harness`), never deleting unrelated files.
- With `--link-project <repo>`: creates or updates `<repo>/.opencode/opencode.jsonc` (preserving all unrelated keys like `mcp`, `model`, `permissions`), adding/updating the managed `instructions` entry (`~/.config/opencode/flutter-harness/INSTRUCTIONS.md`), `skills` entry (`~/.config/opencode/flutter-harness/skills`), optional deterministic `deny_shell_patterns` permission rules (e.g. `git commit *`, `git push *`, `killall *` — enabled by default, opt-out via `--no-shell-guardrails`), and syncing managed subagents into `<repo>/.opencode/agents/` (tagged/tracked in a manifest so removals clean up cleanly without touching user-authored agents!).
- Never overwrites `<repo>/AGENTS.md` or `<repo>/scripts/`.

---

## 4. Edits to Existing Files

| File | Change |
|---|---|
| `harness2/config.py` | Add `FLUTTER_DIR = ROOT / "gym" / "flutter"`, `OPENCODE_BIN = env("HARNESS2_OPENCODE_BIN", "opencode")`; add `"OPENROUTER_API_KEY"` to `SCRUB_ENV` and `"openrouter": ("OPENROUTER_API_KEY",)` to `_PROVIDER_KEYS`; add `"opencode_v2": IMPROVER_MODEL` to `PROPOSER_MODEL_BY_CHANNEL`. |
| `harness2/core/spec.py` | Add `"opencode_v2"` to `CHANNELS`; allow `"opencode_v2"` in `resolve_channel_model()`; allow `prompt_pack="breed"` in `BenchPrompts.__post_init__`; add `"xdg_config_v2"` to `INSTALL_MODES`; add `needs_judge_model: bool = True` to `BenchSpec`. |
| `harness2/core/proposer.py` | Add `Proposer._opencode_v2()` using `opencode_v2` CLI/isolation/parser; update `Proposer.env()` so `"opencode_v2"` keeps `provider_keys(self.spec.model)` without injecting Vertex env vars unless model starts with `google-vertex`. |
| `harness2/core/prompts.py` | Add `"opencode_v2"` surface text in `_build_surface_texts()`; add `BREED_GENERALIZE` and support `prompt_pack="breed"` in `propose()` and `aggregate()` (while keeping standard `select()` with `selection_checks`). |
| `harness2/core/report.py` | Show `partial XX.XX% \| pass XX.X%` for `bench in ("lab", "flutter")`; when `Scored.raw` contains `"telemetry"`, render an efficiency line (`mean wall`, `mean tokens`, `total rollout USD`, `mean steps`). |
| `harness2/benchmarks/tasks.py` | Add `bench == "flutter"` branch in `discover()` reading `gym/flutter/tasks/*/task.toml` and mapping `<task_slug> -> domain` (default `"flutter"`). |
| `harness2/benchmarks/flutter.py` | **New.** `FlutterAdapter`, TOML loaders (`RuntimeConfig`, `AppConfig`, `TaskConfig`), staging, source-snapshot cache, diff collector, replay-based `score()`. |
| `harness2/substrate/opencode_v2.py` | **New.** `OPENCODE_V2_SURFACE`, `OpencodeV2Substrate`, `render_opencode_v2_tree()`, rollout `opencode.jsonc` writer, `parse_v2_events()` + telemetry extractor. |
| `harness2/cli/_common.py` | Add `"flutter"` to `BENCHES`; branch in `make_adapter()` for `"flutter"` (rejecting `--substrate cx`); optionally include non-`"all"` split name in `library_root_for()` when passed, preventing `test`/`train` library pruning by structure. |
| `harness2/cli/run_sweep.py` | Pass `judge=adapter.spec.needs_judge_model` to `require_ready()` at `:145`; pass `split=args.split` to `library_root_for()`. |
| `harness2/cli/judge.py` | Construct `adapter` before `validate_models(judge=adapter.spec.needs_judge_model)`; skip `config.json` judge-model comparison when `not adapter.spec.needs_judge_model`. |
| `harness2/cli/check.py` | Accept `"flutter"` in `--bench`; pass `judge=adapter.spec.needs_judge_model` to `check()`. |
| `harness2/cli/setup.py` | Accept `"flutter"` in `benchmark`; for `"flutter"`, skip `opencode` v1 clone/`bun`/upstream benchmark deps — verify `opencode`, `git`, `flutter`/`dart` on PATH and initialize `gym/flutter/` skeleton directories if absent. |
| `harness2/preflight.py` | Look up upstream repo via `.get(bench)`; for `"flutter"`, skip `missing_runners()` V1 benchmark-overlay check (only require `opencode` binary + `adapter.preflight()`), skip `dependencies/opencode` V1 pin/patch checks, and skip `gcloud` probe when no Vertex model is configured and `not judge`. |
| `harness2/cli/consolidate.py` | **New.** `harness2-consolidate` CLI. |
| `harness2/cli/eval_harnesses.py` | **New.** `harness2-eval` CLI. |
| `harness2/cli/promote.py` | **New.** `harness2-promote` CLI. |
| `scripts/split_tasks.py` | Add `"flutter"` to `--bench` choices. |
| `pyproject.toml` | Register console scripts: `harness2-consolidate`, `harness2-eval`, `harness2-promote`. |
| `docs/FLUTTER_HARNESS.md` | Replace with concise pointer/runbook aligned with this plan (or supersede cleanly during implementation). |

---

## 5. Edge Cases & Failure Modes

1. **OpenCode V2 JSONL event schema drift:** Local `opencode v2.4.3` may use slightly different event field names than V1 (`part.tokens`, `step-finish`, tool call status/output fields). Mitigated by **Gate 0** capturing a real JSONL fixture and locking `parse_v2_events()` to unit tests against it.
2. **Auth isolation when `OPENROUTER_API_KEY` is unset:** Isolated `XDG_DATA_HOME` hides `~/.local/share/opencode/auth.json`. Mitigated by copying `auth.json` (0600) into the temp data dir when `OPENROUTER_API_KEY` is absent, and checking credentials explicitly in `FlutterAdapter.preflight()`.
3. **Setup & build artifacts polluting `diff.patch`:** Running `flutter pub get` or `flutter test` writes `.dart_tool/`, `build/`, `.flutter-plugins-dependencies`, or platform generated files. Mitigated by (a) committing `base` *after* `app.setup`, and (b) adding standard Flutter build/tool paths to `.git/info/exclude` inside the staged workspace before OpenCode starts.
4. **Binary edits & accidental commits in `diff.patch`:** If an agent creates or modifies binary files (e.g. accidental `.png` or `.db`), plain `git diff` omits their bytes and `git apply` fails; if an agent somehow commits (`--no-verify`), `git diff HEAD` would lose its work. Mitigated by (a) blocking commits deterministically via OpenCode V2 `shell` permissions + a workspace `.git/hooks/pre-commit` hook, (b) collecting against the pinned `base_sha` with `git diff <base_sha> --no-color --binary` for `diff.patch` (lossless) and `--no-binary` for `diff.md`, and (c) scoring `no_git_commits`.
5. **macOS process cleanup on timeout:** `flutter test` / `dart` child processes survive if only the parent `opencode` PID is killed. Mitigated by running every rollout and check inside its own process group (`start_new_session=True`) and killing the full process group (`SIGTERM` → 5s grace → `SIGKILL`).
6. **Concurrent `flutter pub get` / `~/.pub-cache` contention:** Running multiple workers concurrently with `flutter pub get --offline` can occasionally contend on pub cache locks. Serialize `app.setup` behind a lightweight per-app threading lock (pub get offline takes ~1–2s, negligible next to multi-minute rollouts).
7. **Empty diff vs crashed rollout:** Distinguish normal completion with no changes (`delivered=False`, marked complete, scored honestly on criteria) from provider 401/429/timeout crash with no parseable events or terminal error event (`RuntimeError`, left unmarked so resume retries, `score()` returns `None`).
8. **Banned words in static `FLUTTER_PROMPTS`:** `BenchPrompts.__post_init__` (`core/spec.py:119-126`) raises `ValueError` on `"benchmark"`, `"evaluation"`, `"grader"`, `"rubric"`, `"score"` in the 6 static meta-prompt fields (never on Flutter app code or task prompts). Unit-test `FLUTTER_PROMPTS` instantiation directly.
9. **Upstream regression safety:** Keep all existing `tests/*.py` passing (including `test_workflow.py`, `test_subprocess_env.py`, `test_env_example.py`) without altering any behavior for `jb`, `lab`, `wb`, or `demo`.

---

## 6. Verification & Build Order

### Gate 0 — OpenCode V2 Runtime Contract Check (before writing parser/launcher)
1. Run one minimal, cheap `opencode run --standalone --auto --archived --format json --model <model> "Reply with OK"` inside a temp directory with isolated `XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_STATE_HOME` / `OPENCODE_DB=":memory:"`, a `skill` deny rule, and a `shell` deny rule (`git commit *`).
2. Verify:
   - Ambient `~/.agents/skills/*` are hidden from the session.
   - `git commit` is deterministically denied by OpenCode V2 `permissions` while `git status` / `git diff` stay allowed.
   - Auth works via `OPENROUTER_API_KEY` (and verify `auth.json` copy fallback if used).
   - Capture the raw JSONL event stream structure (text, reasoning, tool use, tool error, token counts, USD cost) into `tests/fixtures/opencode_v2_events.jsonl`.

### Gate 1 — Unit & Integration Test Suite (offline, zero model spend)
Run `pytest` / `python -m unittest discover -s tests` covering:
- Existing Harness² test suite (all green, zero regressions).
- `tests/test_opencode_v2.py`: `OPENCODE_V2_SURFACE` validation (rejecting `plugin/*.ts`, enforcing skill frontmatter + triggers, allowing `sub_agents/` + `scripts/*.py`), `render_opencode_v2_tree()` layout & `opencode.jsonc` permission generation (including `deny_shell_patterns` and read-only external roots), `parse_v2_events()` against `opencode_v2_events.jsonl` (trajectory + tokens/cost/steps/tool_errors).
- `tests/test_flutter_adapter.py`: using a tiny local fixture Dart package (real `git init` repo with 2 commits: buggy `base_ref` and fixed `HEAD`!), verifying:
  - `stage_workspace()` strips `.git` history, yields empty `git diff <base_sha>` after setup, and installs a working `.git/hooks/pre-commit` blocker.
  - `task_files()` caches the read-only LLM text snapshot with `ASSET_INDEX.txt` and excludes binary blobs (while `stage_workspace()` retains every asset).
  - `collect_deliverable()` captures new + modified files (and even committed changes if `--no-verify` was forced) against `base_sha` without build debris.
  - `score()` replays `diff.patch` cleanly: red at `base_ref`, green on the fix patch, evaluates trajectory criteria (`no_git_commits`, `no_adhoc_python`, `no_dangerous_shell`, `no_temp_files_outside_tmp`), caches on `(diff_hash, events_hash, checks_hash)`, re-runs when `checks/` changes, and returns `None` on dead-agent telemetry.
  - `FLUTTER_PROMPTS` passes `BenchPrompts` validation and renders `prompt_pack="breed"` with generalization rules + `selection_checks`.
  - `Proposer._opencode_v2` argv & scrubbed env (`OPENROUTER_API_KEY` kept for OpenRouter, scrubbed from `dart test` subprocesses).
- `tests/test_flutter_clis.py`: fake-proposer end-to-end tests for `harness2-consolidate`, `harness2-eval` (including telemetry table output), `harness2-promote` (`--dest`, `--link-project` preserving existing `opencode.jsonc`, `--copy-project` leaving `AGENTS.md` untouched), `harness2-check --bench flutter`, and `scripts/split_tasks.py --bench flutter`.

### Gate 2 — First Real End-to-End Flutter Task
1. Author `gym/flutter/runtime.toml`, `gym/flutter/generations/gen0/` (lean Flutter/Dart `H_0`), 1 real **Substrate App** in `gym/flutter/apps/`, and 1 harvested **Task** verified red-at-base / green-at-fix.
2. Run `harness2-check --bench flutter` and `harness2 --bench flutter --dry-run`.
3. Run `harness2-eval --bench flutter --harness gen0=gym/flutter/generations/gen0 --tasks <task_slug>` (1 single rollout!) to confirm live OpenCode V2 execution, diff collection, replay scoring, and token/USD/wall-clock telemetry end-to-end.

### Gate 3 — First Full Breeding Cycle (`gen0` → `gen1`)
1. Harvest 6–10 diverse real Flutter/Dart **Tasks** across 1–3 **Substrate Apps**, verify every check red-at-base / green-at-fix, and create `gym/flutter/splits/v1.json` (`--train-fraction 0.6` or hand-split, e.g. 5–6 train / 3–4 holdout test).
2. **Discover:**
   ```bash
   export HARNESS2_RUNS_DIR=runs/flutter-cycle1
   harness2 --bench flutter --split-file gym/flutter/splits/v1.json --split train --k 1 --mode parallel
   harness2-judge --bench flutter --k 1 --mode parallel
   harness2-judge --bench flutter --k 1 --mode parallel --bases
   harness2-report --bench flutter --k 1 --mode parallel
   ```
3. **Consolidate:**
   ```bash
   harness2-consolidate \
     --base gym/flutter/generations/gen0 \
     --runs-dir runs/flutter-cycle1 --k 1 --mode parallel --split train \
     --out gym/flutter/generations/gen1
   ```
   Review `gym/flutter/generations/gen1/CONSOLIDATION.md` and the component diffs; edit anything questionable by hand.
4. **Evaluate (zero-adaptation holdout test):**
   ```bash
   harness2-eval --bench flutter \
     --harness gen0=gym/flutter/generations/gen0 \
     --harness gen1=gym/flutter/generations/gen1 \
     --split-file gym/flutter/splits/v1.json --split test \
     --replicates 2 --workers 2
   ```
   Compare `Partial %`, `All-Pass %`, `Mean Wall (s)`, `Mean Tokens`, and `USD` across `gen0` vs `gen1`.
5. **Promote (if `gen1` wins):**
   ```bash
   harness2-promote --tree gym/flutter/generations/gen1 --link-project ~/dev/<your_app>
   ```
