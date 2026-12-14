# The Flutter & Dart Harness Gym

Welcome! This guide explains how to use this repository as a personal gym for **breeding, evaluating, and deploying a high-quality, reusable Flutter and Dart agent harness** for [OpenCode](https://opencode.ai) (v2.4+).

If you are new to the terminology, check out [`CONTEXT.md`](../CONTEXT.md) for the project glossary.

---

## 1. The Big Idea

When you ask an AI coding agent to write Flutter or Dart code, its behavior depends heavily on its **harness**: the standing instructions, guardrails, memory, tool guidance, skills, subagents, and helper scripts wrapped around the model.

Instead of hand-tuning prompts or endlessly editing system messages, **the Gym lets you train (breed) that harness on real coding tasks** from your own repositories:

1. **You provide tasks**: A bug fix, a refactor, or a feature addition from an actual Git commit, with deterministic tests to measure success.
2. **The Gym discovers improvements**: It runs your tasks under a baseline harness, investigates what went wrong or what took too long, probes candidate improvements, composes a refined harness, and writes lessons into an **Experience Library**.
3. **You consolidate one harness**: You synthesize a clean, general-purpose **Generation** (`gen1`, `gen2`, ...) from the accumulated library.
4. **You evaluate without cheating**: You test your new candidate harness against the old one on holdout tasks with **zero adaptation**, proving that it genuinely generalizes.
5. **You promote it**: You link your real Flutter apps to the winning harness with a single command.

---

## 2. Quickstart

### Prerequisites

You need:
- macOS or Linux with **Flutter** and **Dart** installed (`flutter --version`).
- **OpenCode v2.4+** installed (`opencode --version`).
- Python 3.12+ with `uv` or `venv`.
- An [OpenRouter](https://openrouter.ai) API key (or active OpenCode login).

### Setup in 3 steps

```bash
# 1. Create and activate a Python virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. Configure your models in .env
cat << 'EOF' > .env
HARNESS2_SOLVER_MODEL=openrouter/deepseek/deepseek-v4.1-flash-1214
HARNESS2_IMPROVER_MODEL=openrouter/google/gemini-3.8-flash
HARNESS2_JUDGE_MODEL=openrouter/google/gemini-3.8-flash
OPENROUTER_API_KEY=sk-or-v1-your-key-here
EOF

# 3. Initialize the gym structure and verify prerequisites
harness2-setup flutter
harness2-check --bench flutter
```

If `harness2-check` reports missing tasks, that's normal—let's create your first app and task!

---

## 3. Adding Your Apps and Tasks

Everything lives in `gym/flutter/`:

```text
gym/flutter/
  runtime.toml          # Machine-level settings, shell guardrails, and MCP setup
  generations/
    gen0/               # Your starting harness baseline (H_0)
  apps/
    my_app.toml         # Substrate app definition
  tasks/
    fix_counter_bug/    # A single task directory
      task.toml         # Task metadata, base commit, and checks
      prompt.md         # What you tell the agent to do
      checks/           # Hidden tests (e.g., behavior_test.dart)
```

### Step 1: Declare a Substrate App (`gym/flutter/apps/<name>.toml`)

Point the gym to a real Flutter or Dart repository on your machine:

```toml
# gym/flutter/apps/notes_app.toml
repo = "~/dev/notes_app"
setup = [["flutter", "pub", "get"]]
setup_offline = [["flutter", "pub", "get", "--offline"]]
toolchain = "flutter"
```

Whenever the gym runs a task for this app, it extracts a clean copy of the code from Git history, runs setup, and executes in a temporary, isolated workspace. It never touches your real checkout.

### Step 2: Harvest a Task (`gym/flutter/tasks/<task_slug>/`)

Pick a real commit from your app's Git history that fixed a bug or implemented a feature:

1. **Find the pre-fix commit**:
   ```bash
   git -C ~/dev/notes_app rev-parse HEAD~1
   ```
2. **Write `task.toml`**:
   ```toml
   # gym/flutter/tasks/fix_duration_parsing/task.toml
   app = "notes_app"
   base_ref = "4f2c1ab"          # The commit BEFORE the fix
   domain = "flutter"
   timeout = 600

   # Criteria to verify the fix
   [[criteria]]
   name = "analyze"
   kind = "cmd"
   cmd = ["dart", "analyze"]

   [[criteria]]
   name = "unit_tests"
   kind = "cmd"
   cmd = ["flutter", "test", "test/unit/duration_test.dart"]

   [[criteria]]
   name = "no_debris"
   kind = "no_matches"
   patterns = ["print(", "debugPrint(", "TODO"]
   ```
3. **Write `prompt.md`**:
   Explain the goal without giving away the exact solution:
   ```markdown
   Parsing ISO 8601 durations currently fails when milliseconds are omitted.
   Update `DurationParser` to support durations without millisecond components
   and ensure unit tests pass.
   ```
4. **(Optional) Add a hidden check**:
   If you have a test that wasn't in the original repository at `base_ref`, put it in `checks/behavior_test.dart`. The gym will only overlay this test during scoring—the agent will never see it during execution.

### Step 3: Create a Train / Test Partition

Once you have a handful of tasks (e.g., 6 to 10):

```bash
python3 scripts/split_tasks.py --bench flutter --train-fraction 0.6 --output gym/flutter/splits/v1.json
```

This splits your tasks into a training set for discovery and a holdout test set for evaluation.

---

## 4. The Breeding Cycle

A breeding cycle takes your current harness generation (starting with `gen0`) and produces a measurably better generation (`gen1`).

```text
 ┌────────────────────────────────────────────────────────┐
 │ 1. DISCOVERY (harness2)                                │
 │    Run training tasks. The gym experiments with edits  │
 │    and records lessons in the Experience Library.      │
 └───────────────────────────┬────────────────────────────┘
                             ▼
 ┌────────────────────────────────────────────────────────┐
 │ 2. CONSOLIDATION (harness2-consolidate)                │
 │    Synthesize one clean, reusable harness (gen1)       │
 │    from gen0 + library lessons. Inspect & edit it.     │
 └───────────────────────────┬────────────────────────────┘
                             ▼
 ┌────────────────────────────────────────────────────────┐
 │ 3. EVALUATION (harness2-eval)                          │
 │    Run gen0 vs gen1 head-to-head on unseen holdout     │
 │    test tasks. Compare pass rates, speed, and tokens.  │
 └───────────────────────────┬────────────────────────────┘
                             ▼
 ┌────────────────────────────────────────────────────────┐
 │ 4. PROMOTION (harness2-promote)                        │
 │    Link the winning generation to your everyday apps.  │
 └────────────────────────────────────────────────────────┘
```

### Phase 1: Discovery (`harness2`)

Run the discovery loop across your training tasks:

```bash
export HARNESS2_RUNS_DIR=runs/flutter-cycle1

# Optional preview
harness2 --bench flutter --split-file gym/flutter/splits/v1.json --split train --k 1 --mode parallel --dry-run

# Run discovery
harness2 --bench flutter --split-file gym/flutter/splits/v1.json --split train --k 1 --mode parallel
```

What happens under the hood:
- The agent attempts each task under `gen0`.
- An improver analyzes the trajectory, drafts scoped invariant and domain improvements, and probes their effects.
- Successful strategies and lessons are recorded in `runs/flutter-cycle1/flutter/library/`.

You can inspect the scores and baseline comparisons at any time:
```bash
harness2-judge --bench flutter --k 1 --mode parallel
harness2-judge --bench flutter --k 1 --mode parallel --bases
harness2-report --bench flutter --k 1 --mode parallel
```

### Phase 2: Consolidation (`harness2-consolidate`)

Next, merge the lessons from the Experience Library into a single new generation:

```bash
harness2-consolidate \
  --base gym/flutter/generations/gen0 \
  --runs-dir runs/flutter-cycle1 --k 1 --mode parallel --split train \
  --out gym/flutter/generations/gen1
```

This creates `gym/flutter/generations/gen1/` and writes `CONSOLIDATION.md`, detailing which skills or rules were added or removed and why. You can open `gen1` in your editor and tweak anything you like before proceeding.

### Phase 3: Evaluation (`harness2-eval`)

Now test whether `gen1` is actually better than `gen0` on unseen holdout tasks. This runs with **zero adaptation** (just plain, fast execution):

```bash
harness2-eval --bench flutter \
  --harness gen0=gym/flutter/generations/gen0 \
  --harness gen1=gym/flutter/generations/gen1 \
  --split-file gym/flutter/splits/v1.json --split test \
  --replicates 2 --workers 2
```

This outputs a side-by-side comparison table:

```text
| Harness | Graded | Partial % | All-Pass % | Mean Wall (s) | Mean Tokens (in/out) | Total USD | Mean Steps | Tool Error Rate |
|---|---|---|---|---|---|---|---|---|
| gen0    | 8/8    | 62.50%    | 50.0%      | 45.2s         | 12,400 / 1,800       | $0.1420   | 8.2        | 12.5%           |
| gen1    | 8/8    | 87.50%    | 75.0%      | 31.8s         | 9,100 / 1,400        | $0.0980   | 5.4        | 2.1%            |
```

If `gen1` has higher pass rates, lower error rates, or uses fewer steps, it wins!

### Phase 4: Promotion (`harness2-promote`)

Deploy the winning generation to your daily OpenCode setup:

```bash
# 1. Render into central OpenCode bundle (~/.config/opencode/flutter-harness/)
harness2-promote --tree gym/flutter/generations/gen1

# 2. Opt your real project in via a clean pointer
harness2-promote --tree gym/flutter/generations/gen1 --link-project ~/dev/my_real_app
```

This adds a managed `instructions` and `skills` pointer to `~/dev/my_real_app/.opencode/opencode.jsonc`. It never overwrites your project's own `AGENTS.md` or scripts.

---

## 5. Summary of CLI Tools

| Command | What it does | When to use |
|---|---|---|
| `harness2-setup flutter` | Prepares gym directories and checks system binaries | Once during setup |
| `harness2-check --bench flutter` | Verifies models, config, and tasks | Before running a sweep |
| `harness2 --bench flutter ...` | Runs the Propose–Probe–Compose discovery loop | Phase 1 (Discovery on train tasks) |
| `harness2-judge --bench flutter ...` | Grades completed rollouts with deterministic criteria | After discovery |
| `harness2-report --bench flutter ...` | Prints pass rates and rollout telemetry | After judging |
| `harness2-consolidate` | Synthesizes a candidate generation (`genN+1`) from the library | Phase 2 (Consolidation) |
| `harness2-eval` | Runs static head-to-head evaluation across generations on test tasks | Phase 3 (Holdout evaluation) |
| `harness2-promote` | Publishes a generation to `~/.config/opencode/flutter-harness/` | Phase 4 (Deployment to daily apps) |

---

## 6. Pro Tips

- **Start with a small task bank**: 4 training tasks and 2 test tasks are plenty to get your first cycle running.
- **Enforce good hygiene**: The gym automatically penalizes ad-hoc inline Python scripts, accidental Git commits, and dangerous shell commands (`git checkout`, `killall`) via built-in checks and OpenCode permissions.
- **Capture machine facts**: Your harness runs on *your* machine. The gym encourages recording helpful local quirks (e.g. slow cold test starts, where specific CLI tools live) in `LongTermMEMORY.md`.
- **Evolve continuously**: Next month, take `gen1`, add a few new tricky tasks, and breed `gen2`—or start fresh from `gen0` with new models!
