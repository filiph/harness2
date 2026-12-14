# Gym Backlog & Next Steps

- [ ] **Breeding Cycle 3 (`gen3`)**: See detailed roadmap and requirements in [`docs/plans/gen3-roadmap.md`](../../docs/plans/gen3-roadmap.md) and [`docs/adr/0003-generic-base-harness-and-modular-skills.md`](../../docs/adr/0003-generic-base-harness-and-modular-skills.md).
  - **Engine foundation**: Relax `tree.py`'s always-on skill body check for `opencode_v2`; inject `Gym Confinement` into gym rollout renderer (`render.py`).
  - **Generic Base Harness**: Strip Dart/Flutter specifics and test-bed confinement out of `systemprompt.md`, `guardrails.md`, and `tool_guidance.md` (keep `LongTermMEMORY.md`).
  - **Self-contained modular skills**:
    - Relocate `scripts/dart_verify.py` into `skills/dart-verify-and-finish/scripts/`.
    - Relocate `scripts/dart_test.py` into `skills/flutter-dart-testing/scripts/`.
    - Expand `dart-state-invariants` to cover defensive assertions, preconditions, and logging parity (`package:logging`).
    - Seed `filiph-sortdart` with class member ordering guidance and `scripts/dart_sort.py`.
  - **Subagents**: Seed `sub_agents/explore` and `sub_agents/reviewer` for high-noise exploration and pre-submission diff audit.
  - **Yardstick**: Update domain improver yardstick with gen3 craft expectations (defensive fail-fast assertions, member ordering, logging parity).
- [ ] Task difficulty mining: probe additional complex commits from `filiph_dart_commits_2026`.
