# Pure Dart Benchmarks via Harness APK

This reference provides the complete setup for benchmarking pure Dart (non-Flutter)
code on real Android devices using Benchmarkhor's `adb_server`.

## Why a Harness APK?

The Dart SDK does not support compiling standalone ELF binaries targeting Android
Bionic (`dart compile exe` only targets GNU/Linux glibc). Packaging your benchmark
inside a minimal Flutter application gives you Flutter's battle-tested AOT Dart runtime
on Android without requiring custom NDK compilation or non-standard binaries.

Because pure Dart benchmarks have no UI frames, they are launched directly via
`am start` as a **Single APK** without requiring an `androidTest` Bridge APK or
instrumentation runner.

## Getting the Harness Project

### Option A: Use the Bundled Harness Template (Recommended)

A pre-configured Flutter harness project is bundled directly in the skill at `<skill-dir>/resources/dart_benchmark_harness/`.

Copy it into your benchmarking directory:
```sh
cp -r <skill-dir>/resources/dart_benchmark_harness ./benchmark_harness
```

#### Resolving the `package:benchmarkhor` Dependency
In `benchmark_harness/pubspec.yaml`, the template defaults to a git dependency. You should use the first option that works in your environment:
1. **Local machine path** (preferred when running on the author's machine):
   ```yaml
   dependencies:
     flutter:
       sdk: flutter
     benchmarkhor:
       path: /Users/filiph/dev/benchmarkhor
   ```
2. **Published package** on pub.dev (if published in the future):
   ```yaml
   dependencies:
     flutter:
       sdk: flutter
     benchmarkhor: ^0.1.0
   ```
3. **Git dependency** (default fallback):
   ```yaml
   dependencies:
     flutter:
       sdk: flutter
     benchmarkhor:
       git:
         url: https://github.com/filiph/benchmarkhor.git
   ```

*Note for LLM agents*: If none of these is obvious from the current environment, ask the user which dependency source they prefer.

### Option B: Scaffold from Scratch

If you prefer to scaffold the harness from scratch:

```sh
flutter create --platforms=android dart_benchmark_harness
```

Add `benchmarkhor` (or the inline `SimpleBenchmarkRecorder` below) and update `lib/main.dart`.

### 1. Minimal `lib/main.dart`

```dart
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';

final statusNotifier = ValueNotifier<String>('Initializing...');

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // On Android, adb_server expects results in the application files directory.
  const package = 'com.example.dart_benchmark_harness';
  final resultDir = Platform.isAndroid
      ? Directory('/sdcard/Android/data/$package/files')
      : Directory.current;

  // Run the benchmark while displaying a minimal UI.
  runApp(const BenchmarkHarnessApp());

  // Allow Flutter to render the first frame before entering CPU-intensive loops.
  await WidgetsBinding.instance.endOfFrame;

  Future<void> updateStatus(String status) async {
    statusNotifier.value = status;
    // Yield to the event loop and allow Flutter's engine to render the frame.
    await Future<void>.delayed(const Duration(milliseconds: 50));
  }

  SimpleBenchmarkRecorder? recorder;
  try {
    debugPrint('Harness: starting benchmark workload...');
    await updateStatus('Setting up recorder...');
    recorder = SimpleBenchmarkRecorder(outputDir: resultDir);

    // 1. Warmup iterations (unmeasured)
    await updateStatus('Running warmup iterations...');
    for (var i = 0; i < 5; i++) {
      benchmarkWorkload();
      await Future<void>.delayed(Duration.zero);
    }

    // 2. Measured iterations (never update UI inside the measured loop!)
    const iterations = 50;
    await updateStatus('Measuring $iterations iterations...');
    for (var i = 0; i < iterations; i++) {
      recorder.measure(() {
        benchmarkWorkload();
      });
      // Yield to the event loop so Android's main looper processes window focus,
      // input events, and lifecycle messages, preventing ANR (5,000ms timeout).
      await Future<void>.delayed(Duration.zero);
    }

    await updateStatus('Completed. Writing DONE sentinel...');
    debugPrint('Harness: completed $iterations iterations. Writing DONE sentinel.');
    await recorder.complete();
    await updateStatus('Done.');
  } catch (e, stack) {
    debugPrint('Harness: error executing benchmark: $e\n$stack');
    // Emitted to logcat first so adb_server detects failure immediately
    // even if disk write permissions fail.
    print('BENCH_FAILED $e');
    statusNotifier.value = 'Failed: $e';
    if (recorder != null) {
      await recorder.fail(e.toString());
    } else {
      try {
        final failedFile = File('${resultDir.path}/FAILED');
        await failedFile.writeAsString(e.toString());
      } catch (_) {}
    }
  }
}

/// The pure-Dart workload to measure. Replace with the function or algorithm under study.
void benchmarkWorkload() {
  final list = List.generate(10000, (i) => 10000 - i);
  list.sort();
}

class BenchmarkHarnessApp extends StatelessWidget {
  const BenchmarkHarnessApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      home: Scaffold(
        body: Center(
          child: ValueListenableBuilder<String>(
            valueListenable: statusNotifier,
            builder: (context, status, _) {
              return Padding(
                padding: const EdgeInsets.all(24.0),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Text(
                      'Pure-Dart Benchmark Harness',
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      status,
                      style: const TextStyle(fontSize: 14, color: Colors.blueGrey),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              );
            },
          ),
        ),
      ),
    );
  }
}

/// A lightweight, zero-dependency iteration recorder matching adb_server's contract.
class SimpleBenchmarkRecorder {
  final Directory outputDir;
  final String filename;
  late final File _file;
  late final IOSink _sink;
  int _iterationCount = 0;
  bool _isClosed = false;

  SimpleBenchmarkRecorder({
    required this.outputDir,
    this.filename = 'iterations.jsonl',
  }) {
    outputDir.createSync(recursive: true);
    _file = File('${outputDir.path}/$filename');
    _sink = _file.openWrite(mode: FileMode.append);
  }

  void recordIteration({required int durationUs}) {
    if (_isClosed) throw StateError('Recorder is closed');
    _iterationCount++;
    final record = {
      'iteration': _iterationCount,
      'durationUs': durationUs,
      'timestampUs': DateTime.now().microsecondsSinceEpoch,
    };
    _sink.writeln(jsonEncode(record));
  }

  T measure<T>(T Function() action) {
    final sw = Stopwatch()..start();
    try {
      return action();
    } finally {
      sw.stop();
      recordIteration(durationUs: sw.elapsedMicroseconds);
    }
  }

  Future<void> close() async {
    if (!_isClosed) {
      await _sink.flush();
      await _sink.close();
      _isClosed = true;
    }
  }

  Future<void> complete({int exitCode = 0}) async {
    await close();
    final doneFile = File('${outputDir.path}/DONE');
    await doneFile.writeAsString('');
    print('BENCH_DONE $exitCode ${outputDir.path} $_iterationCount iterations');
  }

  Future<void> fail(String reason) async {
    // Printed to logcat on Android first so adb_server detects failure immediately
    // even if disk write permissions fail.
    print('BENCH_FAILED $reason');
    try {
      await close();
    } catch (_) {}
    try {
      final failedFile = File('${outputDir.path}/FAILED');
      await failedFile.writeAsString(reason);
    } catch (_) {}
  }
}
```

*(Note: If you have access to `package:benchmarkhor`, you can import `package:benchmarkhor/benchmark_recorder.dart` instead of defining `SimpleBenchmarkRecorder` inline.)*

## Building Variants

For each Variant (e.g. baseline vs improved code):

```sh
flutter clean
flutter build apk --profile --target-platform android-arm64
cp build/app/outputs/flutter-apk/app-profile.apk <session-dir>/<variant>.apk
```

Notice:
- No `assembleProfileAndroidTest` or Gradle androidTest commands.
- Only a single APK file is copied into `<session-dir>` for each variant.

## Writing `session.json`

A pure-Dart session spec specifies `launch_activity` and `expected_result_files: ["iterations.jsonl"]`, and omits `test_apk`:

```json
{
  "schema_version": 1,
  "name": "hash-map-lookup-perf",
  "description": "Comparing standard Map vs optimized hashing implementation",
  "package": "com.example.dart_benchmark_harness",
  "launch_activity": "com.example.dart_benchmark_harness.MainActivity",
  "device_result_dir": "/sdcard/Android/data/com.example.dart_benchmark_harness/files",
  "rounds": 30,
  "expected_result_files": ["iterations.jsonl"],
  "variants": {
    "baseline": {
      "apk": "baseline.apk",
      "source": "git 4f2a1c9"
    },
    "optimized": {
      "apk": "optimized.apk",
      "source": "git 4f2a1c9 + branch-opt"
    }
  }
}
```
