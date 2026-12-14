# Roadmap & Criteria for Generation Candidate: gen3

This document records requirements, new task ideas, and grading criteria to implement when designing and breeding **`gen3`**.

---

## 1. Member Ordering / Sorting as a Graded Check

### Problem
LLMs frequently paste private helper methods (e.g. `_doSomething()`) right into the middle of public methods or between constructors and fields, degrading class readability and violating Dart idioms.

### Requirements for gen3
- **Evaluation via Yardstick**: Rather than engineering complex custom AST checkers in Python, enforce member ordering, defensive assertions, and logging parity via the domain **Yardstick** during Discovery and Reflection, steering candidate harnesses toward these practices.
- **Member Ordering Guidance & Tooling**:
  - Constructors top, public before private, statics first.
  - Provide an automated helper script (`skills/filiph-sortdart/scripts/dart_sort.py`) and skill instructions so that ordering newly added members happens seamlessly without clobbering unsorted legacy files.

---

## 2. Appropriately Defensive Coding (Fail-Fast Principle)

### Problem
LLMs often write "happy path" code without defensive preconditions, allowing invalid states to propagate silently instead of failing fast. Conversely, weaker models sometimes blindly delete valid assertions when a test fails.

### Requirements for gen3
- **Defensive Invariants in `dart-state-invariants`**:
  - Asserting parameter bounds, valid ranges, and non-empty preconditions in constructors.
  - Asserting state preconditions at the beginning of mutating methods (e.g. `assert(isMounted)`, `assert(!_disposed)`).
  - Post-condition assertions after state transitions.
- **Strict Assertion Deletion Rule**: Assertions must **only** be removed when they are provably wrong or being superseded by a tighter contract. Arbitrary deletion of assertions to make tests "pass" is strongly penalized via Yardstick.

---

## 3. Idiomatic Logging Parity

### Problem
In repositories where logging is established across almost every class (such as `dashy`, `giant_robot`, and `bespoke`), LLMs frequently implement new classes, services, or view models with zero logging, breaking diagnostic observability.

### Requirements for gen3
- **Logging Parity**: Expand `dart-state-invariants` to cover logging parity: when an agent introduces a new class, state machine, or significant method in a codebase that uses `package:logging` (e.g. `static final Logger _log = Logger('ClassName');`), it should declare a logger and emit appropriate debug/info/warning messages matching peer classes in the same module.
- **Scored via Yardstick**: Evaluated through the domain improver Yardstick during Discovery.

---

## 4. Self-Contained Skill Tooling Architecture (Scripts Live Inside Skills)

### Problem
In `gen1` and `gen2`, helper scripts were placed at the top-level harness surface (`<harness>/scripts/dart_verify.py`, `<harness>/scripts/dart_test.py`). While this worked within gym rollouts, it created brittle `<harness>` references that broke when skills were exported or loaded as standalone skills in other agent environments.

### Requirements for gen3
- **Tools Live Inside Skills**: Helper scripts bred or used by skills must live inside that skill's own directory (`skills/<skill_name>/scripts/<helper>.py`), exactly like `skills/filiph-dart-refactor/scripts/dart_refactor.py`. Top-level harness `scripts/` should be phased out for skill tooling.
- **Uniform Script Referencing**:
  - In OpenCode, whenever a skill is loaded, the model receives:
    `Base directory for this skill: <base_directory>`
    `Relative paths in this skill (e.g., scripts/, reference/) are relative to this base directory.`
  - In `SKILL.md`, scripts should always be referred to via the skill's base directory (`python3 <skill-dir>/scripts/<script>.py` or relative path) along with direct toolchain fallbacks (`fvm dart analyze`, `fvm flutter test`).
- **Discovery & Training Parity**: The gym rollout renderer should stage `skills/<name>/scripts/` in the exact same structure as production OpenCode, ensuring that references bred during training work identically when the skill is deployed to `~/.agents/skills/` or shared across repositories.

---

## 5. Generic Base Harness & Subagent Delegation

### Problem
In `gen1` and `gen2`, system prompt and guardrail files (`systemprompt.md`, `guardrails.md`) contained Dart/Flutter-specific invariants (such as `assert()` rules, zero-alloc vectors, and `dart analyze` procedures) as well as artificial benchmark confinement rules ("never inspect off-workspace paths"). This polluted non-Dart tasks and crippled normal developer workflows.

### Requirements for gen3
- **Generic Base Harness**: `systemprompt.md`, `guardrails.md`, and `tool_guidance.md` must be strictly language-agnostic and free of test-bed lockdown rules.
- **Gym Confinement Injected in Benchmark Only**: The constraint restricting the agent to workspace and temporary directories is injected via `ENV_DELTA` in `render.py` during gym rollouts, keeping the Canonical Harness prompt files clean.
- **Subagents for High-Noise Subtasks**: Seed `sub_agents/explore` and `sub_agents/reviewer` for exhaustive codebase search and pre-submission diff audit, keeping the primary implementation session lean.
- **Native OpenCode Skill Discovery**: Skills are discovered dynamically via frontmatter descriptions without requiring hardcoded trigger lists in the always-on system prompt.
