// TEMPLATE — copy to `integration_test/<workload>_trial_test.dart` and adapt.
//
// This is one Trial: a single scripted run of one workload, recording every
// Frame the engine reports while it happens. The same file is built once per
// Variant; nothing in here may differ between Variants, or the comparison is
// meaningless. Replace the app-specific parts (marked TODO) and change nothing
// else.
//
// Run it locally before building any APK:
//
//     flutter drive --driver=test_driver/integration_test.dart \
//         --target=integration_test/<workload>_trial_test.dart \
//         --profile --keep-app-running
//
//     adb pull /sdcard/Android/data/<package>/files/frames.jsonl
//
// `--keep-app-running` is not optional: without it `flutter drive` uninstalls
// the app when the Trial ends, and uninstalling wipes
// `/sdcard/Android/data/<pkg>/` along with every Frame in it. `--profile` is not
// optional either — debug-mode numbers measure the debug interpreter, not the
// app.

// TODO: import the app under measurement.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

import 'frame_recorder.dart';

/// How many screens' worth of content the Trial flings past.
///
/// Constants rather than literals so the workload can be read off the top of
/// the file: anyone comparing two Sessions needs to know what "a scroll" meant.
const int screensToScroll = 10;

/// Roughly the speed of a brisk flick, in logical pixels per second.
const double flingSpeed = 3000;

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('TODO: describe the workload in one line', (tester) async {
    // Without `fullyLive` the binding runs on a synthetic clock and
    // `pumpAndSettle` would drive frames as fast as the CPU allows. That floods
    // the raster thread and turns rasterUs, vsyncOverheadUs and totalSpanUs into
    // artefacts of this harness rather than measurements of the app. Everything
    // below therefore waits in real wall-clock time, and never calls
    // `pumpAndSettle`.
    binding.framePolicy = LiveTestWidgetsFlutterBindingFramePolicy.fullyLive;

    final recorder = FrameRecorder();

    // Anything thrown below — a finder that times out, a fling that misses, a
    // route that never opens — must still be reported. Without this the Trial
    // writes nothing at all and the server waits out `trial_timeout_seconds`
    // (up to half an hour) before concluding the app crashed, once per Round.
    try {
      // TODO: pump the app's root widget.
      await tester.pumpWidget(const Placeholder());
      await _settleForReal(tester);

      // --- Warm-up, deliberately NOT recorded -----------------------------
      // Navigate to the screen under measurement, log in, prime caches: all of
      // it belongs before `recorder.start()`, because startup and first-run
      // Frames are not the thing being compared and they are noisy.
      //
      // TODO: navigate to the screen under measurement.

      await _settleForReal(tester, const Duration(seconds: 2));

      // --- Recording starts ------------------------------------------------
      // `start()` first discards Frames the engine has already batched up, so
      // nothing from the warm-up leaks in.
      await recorder.start();

      // Every Frame from here on is tagged with the current phase, so the host
      // can separate "building the route" from "scrolling it". Phases are
      // approximate markers, not exact partitions: a Frame carries whichever
      // phase was current when its timing *arrived*, which smears each boundary
      // by up to one batch (~1s).
      recorder.phase = 'route_build';

      // TODO: trigger the expensive thing, then wait for it to appear.
      await _settleForReal(tester, const Duration(seconds: 1));
      await _waitFor(tester, find.byType(Placeholder));

      recorder.phase = 'scroll';
      final listFinder = find.byType(ListView);
      final screenHeight = tester.getSize(listFinder).height;
      final position = tester
          .state<ScrollableState>(find.byType(Scrollable))
          .position;

      for (var i = 0; i < screensToScroll; i++) {
        await tester.fling(listFinder, Offset(0, -screenHeight), flingSpeed);
        // Long enough for the fling to decelerate on its own. Shorter waits
        // measure overlapping flings, which is a different workload.
        await _settleForReal(tester, const Duration(milliseconds: 900));
      }

      recorder.phase = 'rest';
      await _settleForReal(tester, const Duration(seconds: 2));
      await recorder.stop();

      // --- Recording stopped; now check the workload actually happened -----
      // Because there is no `pumpAndSettle`, the scroll extent is approximate.
      // Assert that the list moved a long way, never that it reached an exact
      // offset: an exact assertion here fails intermittently on a slow device
      // and every such failure costs a whole Trial.
      expect(
        position.pixels,
        greaterThan(screenHeight * screensToScroll / 2),
        reason: 'the flings must have moved the list a long way down',
      );
      expect(
        recorder.frameCount,
        greaterThan(0),
        reason: 'a Trial that records no Frames is not a measurement',
      );

      final directory = await recorder.writeResults();
      debugPrint('Wrote ${recorder.frameCount} Frames to ${directory.path}');
    } catch (error, stackTrace) {
      await recorder.writeFailure(error, stackTrace);
      rethrow;
    }
  });
}

/// Lets real time pass, so the engine renders Frames at its own cadence.
///
/// The live binding's `pump` waits for genuine wall-clock time, unlike the
/// synthetic clock a widget test runs on. This is the only waiting primitive
/// this file uses.
Future<void> _settleForReal(
  WidgetTester tester, [
  Duration duration = const Duration(milliseconds: 150),
]) async {
  await tester.pump(duration);
}

/// Polls until [finder] matches, without pumping frames faster than vsync.
///
/// The replacement for `pumpAndSettle` when you need to wait for something
/// specific to appear.
Future<void> _waitFor(
  WidgetTester tester,
  FinderBase<Element> finder, {
  Duration timeout = const Duration(seconds: 10),
  Duration period = const Duration(milliseconds: 250),
}) async {
  final deadline = DateTime.now().add(timeout);
  while (finder.evaluate().isEmpty) {
    if (DateTime.now().isAfter(deadline)) {
      throw TestFailure('Timed out waiting for $finder.');
    }
    await tester.pump(period);
  }
}
