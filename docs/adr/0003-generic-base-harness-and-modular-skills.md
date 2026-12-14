# Generic Base Harness with Modular Skills and Subagents

The **Canonical Harness** separates language-agnostic core engineering instructions from domain-specific capabilities: the always-on **Base Harness** (`systemprompt.md`, `guardrails.md`, `tool_guidance.md`) is kept strictly generic across programming languages, benchmark-specific confinement ("never inspect off-workspace paths") is decoupled into a gym-only rollout directive (**Gym Confinement**), domain scripts live inside self-contained **Skills** (`skills/<name>/scripts/`), skills are discovered natively in OpenCode V2 via frontmatter descriptions without requiring hardcoded triggers in the system prompt, and high-noise subtasks (codebase exploration, pre-submission review) are delegated to **Subagents**.

## Considered Options

- **Monolithic Always-On Harness (Status Quo in gen1/gen2)**: Inlined Flutter-specific rules (`assert()` contracts, zero-alloc vectors, test run scripts) and benchmark sandbox confinement directly into `systemprompt.md` and `guardrails.md`. Overrode OpenCode defaults for all tasks, bloated context windows, made non-Dart work awkward, and broke when skills were exported outside the harness.
- **Base Routing Table**: Kept a generic prompt with a hardcoded table of domain skill triggers. Still coupled the base prompt to specific domain skills and duplicated OpenCode V2's native `<available_skills>` discovery mechanism.
- **Generic Base Harness + Self-Contained Modular Skills and Subagents**: The base prompt defines universal engineering discipline; domain workflows and their helper scripts live inside self-contained skills (`flutter-dart-testing`, `dart-verify-and-finish`, `filiph-dart-refactor`, `dart-state-invariants`, `filiph-sortdart`); high-noise exploration and reviews run in isolated subagents (`explore`, `reviewer`); and benchmark confinement is injected only during gym rollouts.

## Consequences

- Relaxes `harness2/core/tree.py`'s check requiring skills to be named in the always-on prompt body when running under `opencode_v2` (requiring only a non-empty `description:` in frontmatter).
- Top-level `scripts/` in the harness are phased out; scripts live directly in `<skill>/scripts/` and are addressed via the skill's base directory.
- **Gym Confinement** is injected via `ENV_DELTA` in `render.py` during gym rollouts, keeping production harness prompt files clean.
- Domain craft criteria (member ordering, defensive assertions, logging parity) are guided through the domain **Yardstick** during Discovery reflection rather than maintaining complex custom AST check parsers.
