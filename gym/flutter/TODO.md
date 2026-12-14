# Gym Backlog & Next Steps

- [x] **Breeding Cycle 3 (`gen3`)**: See detailed roadmap and requirements in [`docs/plans/gen3-roadmap.md`](../../docs/plans/gen3-roadmap.md), [`docs/adr/0003-generic-base-harness-and-modular-skills.md`](../../docs/adr/0003-generic-base-harness-and-modular-skills.md), and [`docs/adr/0004-promotion-via-skills-repository.md`](../../docs/adr/0004-promotion-via-skills-repository.md).
  - **Engine foundation**: Relaxed `tree.py`'s always-on skill body check for `opencode_v2`; injected `Gym Confinement` into gym rollout renderer (`render.py`).
  - **Generic Base Harness**: Stripped Dart/Flutter specifics and test-bed confinement out of `systemprompt.md`, `guardrails.md`, and `tool_guidance.md` (kept `LongTermMEMORY.md`).
  - **Self-contained modular skills**:
    - Relocated `scripts/dart_verify.py` into `skills/dart-verify-and-finish/scripts/`.
    - Relocated `scripts/dart_test.py` into `skills/flutter-dart-testing/scripts/`.
    - Expanded `dart-state-invariants` to cover defensive assertions, preconditions, and logging parity (`package:logging`).
    - Seeded `filiph-sortdart` with class member ordering guidance and `scripts/dart_sort.py`.
  - **Subagents**: Seeded `sub_agents/explore` and `sub_agents/reviewer` for high-noise exploration and pre-submission diff audit.
  - **Yardstick**: Updated domain improver yardstick with gen3 craft expectations (defensive fail-fast assertions, member ordering, logging parity).
  - **Evaluation**: Validated `gen3` on holdout tasks (5x faster, 0 timeouts, 50% fewer steps, 0% tool errors).
  - **Promotion**: Updated `harness2-promote` to publish to `~/dev/filiph-skills/harness2` with hand-written precedence in `link.sh`.
- [ ] Task difficulty mining: probe additional complex commits from `filiph_dart_commits_2026`.
