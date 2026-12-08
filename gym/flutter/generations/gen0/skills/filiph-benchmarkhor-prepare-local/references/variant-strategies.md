# Choosing How to Structure Variants for Local Benchmarking

When benchmarking algorithmic code or CPU-bound tasks with `pkg:benchmark_harness` locally, how you structure your variants determines whether the comparison is reliable, reproducible, and easy to maintain.

There are two primary strategies:

---

## Strategy A: Dedicated Entrypoints in `bin/` (Recommended for Algorithmic Comparisons)

When comparing multiple implementations of the same algorithm, data structure, or loop construct (such as in `loop-benchmark`), keep all variants in the same repository tree and provide dedicated entrypoint scripts in `bin/`.

```
my_benchmark/
├── bin/
│   ├── bench_baseline.dart
│   ├── bench_for_in.dart
│   └── bench_cached.dart
├── lib/
│   └── bench.dart
└── local_session/
    └── session.json
```

### Why this is the preferred pattern for algorithms

1. **`benchmark_harness:bench` CLI limitation**: The `benchmark_harness:bench` runner compiles targets in a separate subprocess and **does not pass compile-time flags** (`--dart-define`) through to its child compilation step. Therefore, relying on `--dart-define=VARIANT=...` does not work when using `benchmark_harness:bench`.
2. **Minimal boilerplate**: Each entrypoint is only 5 lines of code:
   ```dart
   import 'package:my_benchmark/bench.dart';

   void main() {
     MyBenchmark('for-in').report();
   }
   ```
3. **Side-by-side inspection**: Both implementations live in the same source tree, making it easy to inspect, diff, and profile.
4. **Shared fixtures and verification**: Both variants share the exact same `setup()` logic, data generation seeds, and checksum sinks, eliminating test drift.

---

## Strategy B: Git Worktrees (For Branch & PR Regressions)

When measuring whether a refactor or PR branch regressed performance against `main` (where both branches use the same API and entrypoint), use `git worktree` instead of creating artificial variant forks in the codebase.

```sh
git worktree add /tmp/bench-baseline main
git worktree add /tmp/bench-feature feature-branch
```

In `local_session/session.json`, point `--target` to the respective worktree paths:

```json
{
  "variants": {
    "baseline": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "aot",
        "--target", "/tmp/bench-baseline/bin/bench.dart"
      ],
      "source": "git:main"
    },
    "feature": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "aot",
        "--target", "/tmp/bench-feature/bin/bench.dart"
      ],
      "source": "git:feature-branch"
    }
  }
}
```

### Key worktree rules
- Both worktrees must have run `dart pub get` before running the session.
- Clean up disposable worktrees after the benchmark session completes (`git worktree remove /tmp/bench-...`).
- The benchmark harness and entrypoint files must exist in both commits.

---

## The Baseline Invariant

In Benchmarkhor's extraction pipeline (`bin/extract_dat.dart`):
- **The first variant listed in `variants` is always treated as the baseline.**
- All differential metrics (`duration_change_<variant>.dat` and `duration_change_ratio_<variant>.dat`) are calculated relative to this first variant.
- By convention, name the first key `"baseline"` or clearly document the reference implementation.
