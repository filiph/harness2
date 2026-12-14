# Flutter Harness Gym

A breeding ground built on Harness² for iteratively evolving a reusable Flutter and Dart agent harness across real repositories.

## Language

### Harnesses

**Execution Harness**:
A self-contained collection of instructions, guardrails, memory, tool guidance, skills, subagents, helper scripts, and plugins that shapes how a fixed model works.
_Avoid_: agent config, prompt pack, base tree

**Base Harness**:
The language-agnostic core of an **Execution Harness** consisting strictly of generic system instructions, universal operational guardrails, and persistent machine memory, devoid of domain-specific idioms or artificial benchmark restrictions.
_Avoid_: core prompt, system base, default prompt

**Canonical Harness**:
A single reusable **Execution Harness** intended for everyday engineering work across repositories, pairing a **Base Harness** with modular domain **Skills** and **Subagents** rather than tuned to one task.
_Avoid_: promoted tree, master harness, final harness

**Skill**:
A modular, on-demand capability directory containing a `SKILL.md` instruction manual, frontmatter description for native discovery, and self-contained helper scripts.
_Avoid_: tool guide, prompt module, recipe, manual

**Subagent**:
An isolated, delegated agent spawned in a child session with its own prompt and context window, used for high-noise subtasks like codebase exploration or pre-submission review to keep the primary session lean.
_Avoid_: worker agent, child prompt, secondary persona

**Generation**:
A numbered milestone of the **Canonical Harness** (`H_0`, `H_1`, ...); each new **Generation** can evolve from an earlier one or start fresh from `H_0`.
_Avoid_: checkpoint, version, release

**Task Harness**:
A temporary **Execution Harness** produced by task-level recursion for a single **Task** during **Discovery**.
_Avoid_: candidate tree, agg harness, adopted tree

### Breeding Cycle

**Breeding Cycle**:
One offline iteration that advances the **Canonical Harness** from one **Generation** to the next through **Discovery**, **Consolidation**, and **Evaluation**.
_Avoid_: training run, gym sweep

**Discovery**:
Running contrastive Propose–Probe–Compose and reflection across training **Tasks** to uncover reusable components and evidence-backed lessons for the **Experience Library**.
_Avoid_: training, online sweep

**Experience Library**:
The per-**Domain** store of adopted **Task Harnesses** and evidence-backed lessons accumulated during **Discovery** to guide later proposals and **Consolidation**.
_Avoid_: memory bank, history, archive

**Consolidation**:
Synthesizing a single general-purpose candidate **Generation** from the starting **Canonical Harness** and the **Experience Library**, stripping away task-specific noise.
_Avoid_: chaining, merging, auto-promotion

**Evaluation**:
A static, zero-adaptation comparison of a candidate **Generation** against its baseline **Generation** on unseen holdout **Tasks** to verify real generalization before **Promotion**.
_Avoid_: test sweep, holdout adaptation

**Promotion**:
Publishing a verified **Generation** as the active **Canonical Harness** for daily Flutter and Dart development by syncing bred capabilities into the local skills repository (`~/dev/filiph-skills/harness2/`) for review before linking into OpenCode.
_Avoid_: deployment, installation

**Domain**:
A grouping label on **Tasks** that partitions the **Experience Library** during **Discovery**; all v1 **Tasks** share a single **Domain**.
_Avoid_: category, split, subset

### Tasks & Verification

**Substrate App**:
A real Flutter or Dart repository that hosts one or more **Tasks**, together with any setup and untracked seed files required to build and test it cleanly.
_Avoid_: benchmark repo, fixture app, target codebase

**Task**:
An implementation-free user prompt paired with a pre-change commit of a **Substrate App** and a set of deterministic **Checks**, never a reference solution.
_Avoid_: problem, case, commit pair

**Check**:
A deterministic verification criterion (such as static analysis, existing tests, a hidden behavioral test, a diff hygiene rule, or a trajectory hygiene rule) run against a collected diff or execution trajectory during scoring, never exposed to the solver or improver.
_Avoid_: rubric, grader test, metric

**Yardstick**:
A qualitative guidance text provided to the improver during **Discovery** describing what good engineering process and code craft look like (e.g. defensive assertions, member ordering, logging parity) without requiring custom deterministic checks.
_Avoid_: rubric, scoring prompt, grading criteria

**Trajectory Hygiene Check**:
A deterministic **Check** that scans the execution trajectory (`events.jsonl`) during scoring for anti-patterns—such as repetitive identical command loops, off-workspace exploration, or destructive commands—without using an LLM.
_Avoid_: agent lint, trajectory audit, behavioral metric

**Gym Confinement**:
A benchmark-only prompt directive injected during **Discovery** and **Evaluation** that restricts tool interactions strictly to the workspace and temporary directories, preventing benchmark data leakage without contaminating the **Canonical Harness**.
_Avoid_: prompt lockdown, sandbox rule, test-bed guardrail

## Example Dialogue

**Developer**: I finished running the training tasks — can I promote the last task's harness straight into my Flutter apps?

**Domain Expert**: No, that's only a **Task Harness** tuned to one task, not a **Canonical Harness**. Run **Consolidation** over the **Experience Library** first to produce a candidate **Generation**, then prove it beats the previous **Generation** in **Evaluation** before **Promotion**.

**Developer**: And in **Evaluation**, does it run Propose–Probe–Compose again on the holdout tasks?

**Domain Expert**: Never — **Evaluation** runs the candidate **Generation** statically with zero adaptation, matching how you actually use the **Canonical Harness** day to day.
