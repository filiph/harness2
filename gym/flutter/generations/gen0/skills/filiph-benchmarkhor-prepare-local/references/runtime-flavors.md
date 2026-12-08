# Dart Runtime Flavors in Local Benchmarks

The `benchmark_harness:bench` CLI allows running the same Dart benchmark code across multiple execution runtimes (flavors). This guide explains each flavor, its prerequisites, and how to configure multi-flavor comparisons in `session.json`.

---

## Supported Runtime Flavors

| Flavor | Dart Command Equivalent | Host Requirements | Execution Mode | Best Used For |
|---|---|---|---|---|
| `aot` | `dart compile exe <target>` | Dart SDK | Native binary execution | CPU-bound algorithms, production simulation, matching Flutter AOT semantics |
| `jit` | `dart run <target>` | Dart SDK | Dart VM with JIT compilation | VM profiling, fast iteration, testing JIT inline cache behavior |
| `wasm` | `dart compile wasm <target>` | Dart SDK, Node.js (`node` on PATH) | Wasm bytecode in V8 / Node.js | Flutter Web / Wasm performance, compiler backend comparisons |
| `js` | `dart compile js <target>` | Dart SDK, Node.js (`node` on PATH) | JavaScript in Node.js | Legacy Web performance, dart2js comparisons |

---

## Configuring Flavors in `session.json`

Specify the flavor using the `--flavor` flag in the `args` array:

```json
{
  "variants": {
    "for-loop-aot": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "aot",
        "--target", "../bin/bench_for_loop.dart"
      ],
      "source": "AOT native build"
    },
    "for-loop-jit": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "jit",
        "--target", "../bin/bench_for_loop.dart"
      ],
      "source": "JIT VM execution"
    },
    "for-loop-wasm": {
      "executable": "dart",
      "args": [
        "pub", "global", "run", "benchmark_harness:bench",
        "--flavor", "wasm",
        "--target", "../bin/bench_for_loop.dart"
      ],
      "source": "Wasm compilation running on Node.js"
    }
  }
}
```

---

## Key Considerations

### 1. Compilation Overhead
`benchmark_harness:bench` compiles the target script when invoked:
- For `aot`, `wasm`, and `js`, compilation occurs during each trial.
- Set `trial_timeout_seconds` in `session.json` (typically `60` seconds) so compilation plus execution easily finishes within the limit.
- Factor this into total wall-clock estimates: `rounds × variants × (compilation + execution + telemetry ~ 3-5s)`.

### 2. Node.js for WASM and JS
To run `--flavor wasm` or `--flavor js`, `node` must be executable in your current shell environment. Verify beforehand:
```sh
node --version
```
If `node` is absent, trials for WASM or JS variants will fail immediately and record failure in the session log.

### 3. JIT Warmup vs AOT Predictability
- **JIT**: The Dart VM starts in interpreter/unoptimized mode and compiles hot functions on background threads. Warmup passes (`warmup()`) in your `BenchmarkBase` are essential for JIT to stabilize.
- **AOT**: Native code is pre-compiled. Timing variance is lower and startup is instant, but compiler optimizations (inlining, loop unrolling) are fixed at compile time.
