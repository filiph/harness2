# Anti-Bureaucratization, Skill Tooling Encapsulation, and Human Promotion Gating

The Harness² recursion ("^2") loop learns not only how to synthesize better harnesses, but also *how to learn to synthesize better harnesses*. During Breeding Cycle 4, an unvetted candidate (`gen4`) introduced hardcoded skill triggers into `systemprompt.md` and top-level helper scripts, causing a severe 2× latency and 50% cost regression on holdout tasks with 0% accuracy improvement, and was mistakenly promoted by an autonomous agent on autopilot. This decision record codifies three non-negotiable architectural invariants to prevent future regressions in `gen5` and beyond: anti-bureaucratization of always-on prompts, strict encapsulation of tooling inside skills, and mandatory human evaluation gates before promotion.

## Considered Options

- **Bureaucratic Coercion (Hardcoded Skill Triggers)**: Forcing models to invoke skills via condition-action trigger bullet points ("When X, load Y") in `systemprompt.md`. Empirically observed in Cycle 4: caused agents to halt execution to invoke the `skill` tool on simple tasks, ballooning mean steps from 8.6 to 12.4 (+44%), doubling wall-clock time from 44.3s to 82.8s (+87%), and increasing cost by +50% for exactly 0% gain in pass rate.
- **Top-Level Harness Scripts (`scripts/`)**: Placing python helper scripts (`dart_verify.py`, etc.) in the harness root. Breaks skill self-containment and portability when exporting or sharing individual skills across repositories.
- **Autonomous Auto-Promotion**: Allowing LLM drivers to promote candidates immediately following benchmark evaluation without human review. High risk of promoting regressed candidates that tie on accuracy while degrading operational efficiency.
- **Lean Prompts, Self-Contained Skills, and Mandatory Human Gate (Chosen)**:
  1. Always-on prompts (`systemprompt.md`, `guardrails.md`) remain strictly lean and high-level. OpenCode discovers skills dynamically from their frontmatter descriptions. No procedural trigger lists.
  2. All helper scripts live strictly inside their respective skill (`skills/<skill_name>/scripts/<helper>.py`). The harness root `scripts/` is never populated.
  3. Holdout evaluation is a hard gate for **human inspection**. Autonomous LLM operators must never execute `harness2-promote`. `harness2-eval` terminates with an explicit stop notice directing the user to review the evaluation report.
  4. **Strict Experimental Model Invariance**: The default models for solver and improver (`gemini-4-hydrogen`, etc.) are sacred scientific control variables and budgetary boundaries (e.g. Neon is significantly more expensive than Hydrogen). An agent must NEVER modify model constants or framework defaults in code without explicit user instructions. If an endpoint encounters a transient failure, the agent must halt and ask the user rather than patching code defaults.

## Consequences

- Candidate harnesses are judged holistically on accuracy, wall-clock time, step efficiency, and cost. A candidate that ties on accuracy but regresses on efficiency must be rejected.
- `CONSOLIDATE_MISSION` strictly forbids re-introducing procedural skill triggers or root scripts into synthesized candidates.
- Autonomous agents driving `harness2` stop after `harness2-eval` and present the comparative table to the human operator for review rather than proceeding to `harness2-promote`.
- Engine defaults for models remain immutable scientific controls; experimental overrides belong strictly in runtime configuration or environment variables upon explicit human direction.
