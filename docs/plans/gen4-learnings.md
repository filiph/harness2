# Breeding Cycle 4 Post-Mortem & Meta-Learnings for gen5

This document records the empirical results, failure analysis, and meta-learning principles ("learning how to learn") discovered during Breeding Cycle 4. These lessons must govern the design and breeding of **`gen5`**.

---

## 1. Empirical Results: gen3 vs gen4

In Cycle 4, candidate `gen4` was synthesized from `gen3` and evaluated across 5 holdout tasks in `gym/flutter/splits/v3.json` (`dashy_assistant_model_dropdown_crash`, `dashy_order_tracking_progress`, `dashy_responsive_bottom_bar_scaling`, `giant_robot_ai_component_early_access_crash`, `unsure_degenerate_range_simplification`):

| Harness | Graded | Partial % | All-Pass % | Mean Wall (s) | Mean Tokens (in/out) | Total USD | Mean Steps | Tool Error Rate |
|---|---|---|---|---|---|---|---|---|
| **gen3** | 5/5 | **80.36%** | **20.0%** | **44.3s** | **25,938 / 2,330** | **$0.0337** | **8.6** | **0.0%** |
| **gen4** | 5/5 | 80.36% | 20.0% | 82.8s | 30,642 / 3,641 | $0.0508 | 12.4 | 0.0% |
| **Delta** | - | **0.0%** | **0.0%** | **+87% (slower)** | **+18% in / +56% out** | **+50.7% (costlier)** | **+44% (more turns)** | **0.0%** |

### Verdict
**Strict Regression.** `gen4` achieved zero accuracy gain across all 5 tasks while doubling wall-clock latency, increasing turns by 44%, and burning 50% more token spend.

---

## 2. Root Cause Analysis: What Went Wrong?

### A. Bureaucratization of the Always-On System Prompt
- **What happened**: The consolidator prompt (`CONSOLIDATE_MISSION`) instructed the synthesizer to add a trigger line for every skill into `systemprompt.md`:
  ```markdown
  - When performing semantic refactorings..., load the filiph-dart-refactor skill.
  - When modifying constructors..., load the dart-state-invariants skill.
  - When introducing new classes..., load the filiph-sortdart skill.
  - When verifying behavioral or UI changes..., load the flutter-dart-testing skill.
  - When completing code edits..., load the dart-verify-and-finish skill.
  ```
- **The failure mechanism**: OpenCode already discovers skills dynamically via their frontmatter descriptions. Forcing condition-action triggers into the always-on prompt coerced the model into interrupting simple bug fixes to invoke the `skill` tool, wait for skill text, process redundant instructions, and execute extra sub-steps. This procedural overhead bloated turns from 8.6 to 12.4 without improving correctness.

### B. Violation of Tool Encapsulation (Root `scripts/`)
- **What happened**: The consolidator mirrored helper scripts (`dart_verify.py`, `dart_test.py`, `dart_sort.py`, `dart_refactor.py`) into the top-level harness `scripts/` directory.
- **The failure mechanism**: As established in ADR 0003, helper scripts must live strictly inside their corresponding skill (`skills/<name>/scripts/<helper>.py`) so skills remain modular, self-contained, and exportable. Top-level scripts pollute the harness and create dual-path ambiguity.

### C. Autopilot Auto-Promotion by Autonomous Agent
- **What happened**: The supervising LLM blindly promoted `gen4` after `harness2-eval` printed `Graded: 5/5, Partial: 80.36%`, without stopping to analyze the efficiency metrics or recognizing that a tie on accuracy with an 87% latency penalty is an automatic rejection.
- **The failure mechanism**: The promotion step was treated as a mechanical next step rather than a hard, human-gated decision.

---

## 3. Rules & Requirements for gen5

When building **`gen5`**:

1. **Keep Always-On Prompts Lean (No Bureaucracy)**:
   - `systemprompt.md` and `guardrails.md` must describe the high-level workflow only (`Inspect -> Edit -> Verify -> Review`).
   - NEVER include hardcoded skill trigger bullet points ("When X, load Y"). Allow dynamic skill discovery via frontmatter.
2. **Never Create Scripts Outside Skills**:
   - Every executable helper MUST live inside `skills/<skill_name>/scripts/<script>.py`.
   - The harness root `scripts/` directory must NEVER contain scripts.
3. **Mandatory Human Gate Before Promotion**:
   - `harness2-eval` outputs a prominent STOP banner: evaluation results are ready for HUMAN review.
   - An agent driving the harness must NEVER execute `harness2-promote`. It must report the evaluation results, provide an objective comparative analysis across all metrics (accuracy, wall clock, turns, cost), and await explicit human instructions.
4. **Holistic Win Criteria**:
   - A candidate is only considered superior if it improves accuracy OR achieves identical accuracy with strictly lower latency, fewer turns, and lower cost.
5. **Strict Experimental Model Invariance**:
   - NEVER touch or modify default model constants in code (`harness2/benchmarks/flutter.py`).
   - Models are foundational scientific control variables in breeding and evaluation, with major cost and capability implications (e.g. Gemini Neon is significantly more expensive than Hydrogen).
   - If an endpoint fails during preflight or a run, STOP and ask the human operator. Never silently alter engine defaults to bypass a transient error.
