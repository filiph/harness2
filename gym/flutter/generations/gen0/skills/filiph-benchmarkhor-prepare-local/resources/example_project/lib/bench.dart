import 'dart:math';

import 'package:benchmark_harness/benchmark_harness.dart';

const int kDatasetSize = 100000;
const int kWarmupPasses = 2;
const int kMeasuredIterations = 30;

/// Executes the algorithm or data operation under test.
///
/// Returns an accumulated value to feed into the checksum sink.
@pragma('vm:prefer-inline')
num executeWorkload(List<int> list, String variant) {
  num sum = 0;
  switch (variant) {
    case 'baseline':
      // Baseline implementation: standard index iteration without caching length
      for (var i = 0; i < list.length; i++) {
        doNotOptimizeAway(i);
        sum += pow(list[i], 2);
      }
    case 'optimized':
      // Optimized implementation: cached collection length
      final length = list.length;
      for (var i = 0; i < length; i++) {
        doNotOptimizeAway(i);
        sum += pow(list[i], 2);
      }
    default:
      throw ArgumentError('Unknown benchmark variant: $variant');
  }
  return sum;
}

/// A benchmark harness wrapping algorithmic workloads.
class ExampleBenchmark extends BenchmarkBase {
  final String variant;
  late final List<int> data;
  num lastChecksum = 0;

  ExampleBenchmark(this.variant) : super('ExampleBenchmark.$variant');

  @override
  void setup() {
    // Populate or reset data structures before measurement begins.
    data = List.generate(kDatasetSize, (i) => i);
  }

  @override
  void exercise() => run();

  @override
  void run() {
    lastChecksum += executeWorkload(data, variant);
  }

  @override
  void teardown() {
    // Print the checksum to ensure the compiler cannot optimize away
    // the computation or dead-strip the loop.
    if (lastChecksum == 0) {
      print('Notice: checksum was zero');
    }
  }

  /// Custom measurement loop executing warmup passes followed by
  /// measured iterations, returning the average microsecond score per iteration.
  @override
  double measure() {
    setup();

    // Warmup passes: discard results to prime instruction caches.
    _runIterations(warmup, kWarmupPasses);

    // Measured iterations: record execution duration.
    final result = _runIterations(exercise, kMeasuredIterations);

    teardown();
    return result.score;
  }
}

int _doNotOptimizeSink = 0;

/// Prevents the compiler from dead-stripping loop variables.
@pragma('vm:never-inline')
void doNotOptimizeAway(int value) {
  _doNotOptimizeSink += value;
}

class _BatchMeasurement {
  final int elapsedMicros;
  final int iterations;

  _BatchMeasurement(this.elapsedMicros, this.iterations);

  double get score => elapsedMicros / iterations;
}

_BatchMeasurement _runIterations(void Function() fn, int count) {
  final watch = Stopwatch()..start();
  for (var i = 0; i < count; i++) {
    fn();
  }
  final elapsed = watch.elapsedMicroseconds;
  return _BatchMeasurement(elapsed, count);
}
