---
name: filiph-benchmarkhor-prepare-local
description: Prepare a local Benchmarkhor benchmarking session on the host machine using pkg:benchmark_harness and bin/local_runner.dart. Use when the user wants to benchmark CPU-bound Dart algorithms, loops, data structures, math, serialization, or compiler optimizations on macOS across runtimes (AOT, JIT, WASM) without packaging Android APKs or using the adb_server rig. Explains creating BenchmarkBase workloads, dedicated bin/ entrypoints, local_session/session.json, running smoke verification, and handing over local_runner, extract_dat, and plot commands.
disable-model-invocation: true
---

# Prepare Local Benchmarks for Benchmarkhor

Benchmarkhor answers one fundamental question: *did this change make the code faster or slower?*

While `filiph-benchmarkhor-prepare-apks` targets physical Android devices via APK packaging and the `adb_server` rig, **`filiph-benchmarkhor-prepare-local`** runs entirely on your local machine using Benchmarkhor's **Local Runner** (`bin/local_runner.dart`) and `pkg:benchmark_harness`.

Local benchmarks are ideal for:
- **Pure Dart algorithmic performance**: CPU-bound loops, collections, math, parsing, serialization, and data structures.
- **Cross-runtime comparisons**: Measuring the identical code under Native AOT (`dart compile exe`), JIT (`dart run`), WebAssembly (`wasm`), or JavaScript (`js`).
- **Fast iteration**: Running 50–400 interleaved rounds on macOS with sub-millisecond precision without the overhead of building APKs or connecting devices.

Your job is everything up to the execution handover: the `BenchmarkBase` workload, the dedicated entrypoint scripts, `local_session/session.json`, and local smoke verification. Running the full session and plotting the results are handed over to the user via standard CLI commands (see [Where you stop](#where-you-stop)).

---

## Non-Negotiable Requirements

### 1. Global Activation of `benchmark_harness`
The local runner delegates trial compilation and execution to `dart pub global run benchmark_harness:bench`.
Before running a session, ensure `benchmark_harness` is activated globally:
```sh
dart pub global activate benchmark_harness
```

### 2. The Standard Stdout Contract
`local_runner.dart` captures child subprocess stdout and extracts the benchmark score using this exact regular expression:
```dart
RegExp(r'\(RunTime\):\s*([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)\s*us')
```
Calling `.report()` on any `BenchmarkBase` instance automatically prints this standard format:
```
MyBenchmark.variant(RunTime): 142.5 us.
```
**Never** alter or suppress this output format, or `local_runner` will report an unparseable trial failure.

### 3. The Baseline Invariant
In Benchmarkhor (`bin/extract_dat.dart`):
- **The first variant listed under `"variants"` in `session.json` is always treated as the baseline.**
- All differential metrics (`duration_change_<variant>.dat` and `duration_change_ratio_<variant>.dat`) are calculated relative to this first entry.
- By convention, name the first key `"baseline"` or clearly place the reference variant first.

---

## The Core Concept: Dedicated Entrypoints in `bin/`

Unlike whole Flutter apps (which compare git states), algorithmic microbenchmarks are best organized with **dedicated entrypoint scripts in `bin/`** within the same repository (see `loop-benchmark` for the canonical example).

Why dedicated entrypoints?
- The `benchmark_harness:bench` CLI compiles and spawns the target script in a fresh child process.
- **It does not forward `--dart-define` flags** to its child compiler.
- Dedicated 5-line entrypoint scripts (e.g., `bin/bench_for_loop.dart`, `bin/bench_for_in.dart`) provide reliable, deterministic entrypoints for each variant while sharing the exact same test fixture, dataset, and checksum sinks in `lib/bench.dart`.

*(For comparing PR branches or refactors against `main` using the same entrypoint, see [references/variant-strategies.md](references/variant-strategies.md) for using `git worktree`.)*

---

## Workflow

### 1. Establish What is Being Compared
Determine:
- **The Workload**: What algorithm, loop, data structure, or operation is being tested?
- **The Variants**: Which implementations are being compared? (e.g. `for-loop`, `for-in`, `while`, `cached-length`)
- **The Flavors**: Will you test Native AOT only (`--flavor aot`), or also JIT (`--flavor jit`) and WASM (`--flavor wasm`)? See [references/runtime-flavors.md](references/runtime-flavors.md).
- **Rounds**: How many rounds? 50–100 rounds for a quick look; 300–400 rounds for subtle effects or high publication rigor.

### 2. Write the Benchmark Workload (`lib/bench.dart`)
Implement a subclass of `BenchmarkBase` from `package:benchmark_harness`.

Follow these three rules to ensure valid measurements:
1. **Prevent Dead-Code Elimination (DCE)**: Compilers (especially Dart AOT) will strip out loops whose results are never read. Accumulate results into a checksum sink in `run()` and print/consume it in `teardown()`. Use `@pragma('vm:never-inline')` helper functions if necessary.
2. **Setup and Teardown Outside Measurement**: Allocate memory, seed random data, and initialize lists in `setup()`, not in `run()`.
3. **Control Iteration Resolution in `measure()`**: Override `measure()` to run explicit unmeasured warmup passes (`warmup()`) followed by a fixed number of measured iterations (`exercise()`), returning the microsecond duration per iteration.

```dart
import 'dart:math';
import 'package:benchmark_harness/benchmark_harness.dart';

const int kDatasetSize = 100000;
const int kWarmupPasses = 2;
const int kMeasuredIterations = 30;

class MyBenchmark extends BenchmarkBase {
  final String variant;
  late final List<int> data;
  num lastChecksum = 0;

  MyBenchmark(this.variant) : super('MyBenchmark.$variant');

  @override
  void setup() {
    data = List.generate(kDatasetSize, (i) => i);
  }

  @override
  void exercise() => run();

  @override
  void run() {
    lastChecksum += executeAlgorithm(data, variant);
  }

  @override
  void teardown() {
    if (lastChecksum == 0) print('Checksum zero');
  }

  @override
  double measure() {
    setup();
    // Warmup
    _batchRun(warmup, kWarmupPasses);
    // Measured iterations
    final result = _batchRun(exercise, kMeasuredIterations);
    teardown();
    return result.score;
  }
}
```
*(A complete, runnable package is bundled in `resources/example_project/`.)*

### 3. Create Dedicated Entrypoints in `bin/`
Create one lightweight file per variant in `bin/`:

`bin/bench_baseline.dart`:
```dart
import 'package:my_benchmark/bench.dart';

void main() {
  MyBenchmark('baseline').report();
}
```

`bin/bench_optimized.dart`:
```dart
import 'package:my_benchmark/bench.dart';

void main() {
  MyBenchmark('optimized').report();
}
```

### 4. Write `local_session/session.json`
Create a directory named `local_session/` and author `session.json`.

Notice:
- `local_runner` sets the working directory to `sessionDirPath` (where `session.json` lives), so `--target` paths are relative to `local_session/` (e.g. `../bin/bench_baseline.dart`).
- First variant listed is the baseline.

```json
{
  "schema_version": 1,
  "name": "my-algorithm-comparison",
  "description": "Local benchmark session comparing baseline and optimized implementations.",
  "rounds": 100,
  "trial_timeout_seconds": 60,
  "variants": {
    "baseline": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "aot",
        "--target", "../bin/bench_baseline.dart"
      ],
      "source": "baseline implementation in AOT"
    },
    "optimized": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "aot",
        "--target", "../bin/bench_optimized.dart"
      ],
      "source": "optimized implementation in AOT"
    }
  }
}
```

### 5. Verify Locally Before Handover
Run a fast smoke-test on the entrypoints directly to confirm compilation and stdout output:

```sh
# 1. Direct VM test
dart bin/bench_baseline.dart

# 2. benchmark_harness:bench AOT compilation & execution test
dart pub global run benchmark_harness:bench --flavor aot --target bin/bench_baseline.dart
```

Verify that:
- Exit code is 0.
- Output contains `(RunTime): <number> us.`.

---

## Where you stop

Once the harness files, entrypoints, and `local_session/session.json` are in place and smoke-verified, **stop and present the handover instructions to the user**.

Summarize:
1. The variants created and their entrypoints in `bin/`.
2. The runtime flavors chosen (e.g. AOT, JIT).
3. The planned round count (`rounds`) and estimated duration (`rounds × variants × ~3-5s`).
4. The exact CLI commands to run the session, extract data, and plot results:

### Step 1: Run the Local Session
From the benchmarkhor repository root (or using the installed executable):
```sh
dart bin/local_runner.dart /path/to/my_benchmark/local_session
```
*Note: This runs the planned rounds in randomized variant order, recording non-privileged host telemetry (thermal pressure, CPU brand, load average) before and after each trial.*

### Step 2: Extract Statistical Metrics
Extract the duration and change ratio `.dat` files:
```sh
dart bin/extract_dat.dart /path/to/my_benchmark/local_session
```
*Creates `.dat` files in `local_session/dat_files/`.*

### Step 3: Plot and Analyze Results
Visualize the distribution and relative percentage change:
```sh
# Plot change ratio violin plot relative to baseline
dart bin/plot.dart violin /path/to/my_benchmark/local_session/dat_files/duration_change_ratio_*.dat -o plot_ratio.svg

# Plot raw duration distributions
dart bin/plot.dart violin /path/to/my_benchmark/local_session/dat_files/duration_*.dat -o plot_duration.svg
```

---

## Common Traps & Pitfalls

| Trap | Symptom | How to Avoid |
|---|---|---|
| **Dead-Code Elimination** | Benchmark runs in 0.0 us or shows impossible 1000x speedup | Feed results into a checksum sink; consume checksum in `teardown()`; use `@pragma('vm:never-inline')`. |
| **`benchmark_harness` not activated** | `Cannot find global package benchmark_harness` | Run `dart pub global activate benchmark_harness` once on the machine. |
| **Passing `--dart-define` to `bench`** | Environment flags ignored in child process | Use dedicated `bin/bench_<variant>.dart` entrypoints instead of `--dart-define`. |
| **Incorrect Relative Target Path** | `Target file does not exist` | Remember `local_runner` runs from `local_session/`, so targets in `bin/` must be prefixed with `../bin/...`. |
| **Node.js missing for WASM/JS** | Trial fails immediately when testing `--flavor wasm` or `js` | Ensure `node` is installed and on `$PATH` before adding WASM/JS variants. |
| **Baseline ordered second** | Change ratios are inverted (`baseline / variant` instead of `variant / baseline`) | The **first** variant listed under `"variants"` in `session.json` is always the baseline. |
