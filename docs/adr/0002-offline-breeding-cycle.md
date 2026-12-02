# Use an offline three-stage Breeding Cycle instead of online adaptation or chaining

The `flutter` gym evolves a single reusable **Canonical Harness** across versioned **Generations** (`H_0`, `H_1`, ...) through three distinct stages — **Discovery** (Harness² Propose–Probe–Compose + Reflection with generalization-enforcing prompts), **Consolidation** (synthesizing one clean candidate **Generation** from the starting harness and the **Experience Library**), and **Evaluation** (zero-adaptation static head-to-head comparison against the baseline **Generation** on unseen holdout **Tasks**) — rather than deploying online per-task adaptation or chaining one task's adapted harness into the next domain.

## Considered Options

- **Standard Harness² online adaptation (`prompt_pack="adapt"`)**: Built for test-time compute (4k rollouts per live task) and explicitly encourages encoding task-specific workspace facts (`"in this workspace..."`). Unsuitable for daily coding where you want one fast, general-purpose harness with zero adaptation overhead.
- **Direct task chaining (`FLUTTER_BASE_HARNESS` from one task's `agg1`)**: Picking a single task's adapted **Task Harness** drops components that were irrelevant to that task while carrying over task-specific noise; it is not a merge of the **Experience Library**.
- **Sequential carry-forward evolution**: Threading a single mutable harness directly from task `i` to `i+1` risks catastrophic forgetting and overfitting to the most recent task on small task sets.
- **Offline Breeding Cycle (Discover → Consolidate → Static Evaluate)**: Preserves Harness²'s unmodified contrastive Propose–Probe–Compose discovery and reflection machinery, enforces cross-repository generalization in prompts, adds an explicit human-reviewable **Consolidation** step, and gates **Promotion** on cheap (1× rollout) zero-adaptation holdout **Evaluation**.

## Consequences

- Adds three focused CLIs (`harness2-consolidate`, `harness2-eval`, `harness2-promote`) and a generalization-enforcing prompt mode (`prompt_pack="breed"`) without altering Harness²'s core recursion or scheduler invariants.
- Each **Generation** is a plain versioned directory (`gym/flutter/generations/<name>/`), allowing future cycles to either build on `H_N` or restart fresh from `H_0` with new **Tasks** and **Checks**.
