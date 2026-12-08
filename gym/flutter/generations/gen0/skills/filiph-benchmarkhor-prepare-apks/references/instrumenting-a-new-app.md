# Instrumenting an app that has never been measured

Read this only when the checks in step 2 of `SKILL.md` found something missing.
Do all of it before building any **Variant** — this is what "the harness goes in
first" means. Half-instrumenting and then discovering the gap after a four-minute
build is the common way to waste an afternoon.

Everything here is a one-time cost per app. Once it is committed, every future
benchmark is just a new Trial file.

## 1. Dependencies

```yaml
dev_dependencies:
  integration_test:
    sdk: flutter
  flutter_test:
    sdk: flutter

dependencies:
  path_provider: ^2.0.0   # any 2.x; the recorder needs it to find the result dir
```

`path_provider` is a real dependency, not a dev one: the frame recorder runs
inside the app process and uses it to locate `/sdcard/Android/data/<pkg>/files`,
which is the one place `adb pull` can reach without root.

## 2. The frame recorder

Copy `resources/frame_recorder.dart` verbatim to
`integration_test/frame_recorder.dart`. See `SKILL.md` step 3.

## 3. The driver stub

`test_driver/integration_test.dart`:

```dart
import 'package:integration_test/integration_test_driver.dart';

Future<void> main() => integrationDriver();
```

This exists only because `flutter drive` requires a `--driver` argument for the
local verification loop. It carries no profiling logic and is never involved when
the rig runs a Trial: the app measures itself, because `am instrument` runs with
no host process and no VM-service connection to drive a `traceAction` from.

## 4. The Bridge APK's entry point

`android/app/src/androidTest/java/<package/path>/MainActivityTest.java`, with the
package line matching your app's Android package:

```java
package com.example.your_app;

import androidx.test.rule.ActivityTestRule;
import dev.flutter.plugins.integration_test.FlutterTestRunner;
import org.junit.Rule;
import org.junit.runner.RunWith;

@RunWith(FlutterTestRunner.class)
public class MainActivityTest {
  @Rule
  public ActivityTestRule<MainActivity> rule =
      new ActivityTestRule<>(MainActivity.class, true, false);
}
```

That is the entire **Bridge APK**. It contains no Dart, no Variant and no
measurement logic — it launches `MainActivity`, and whichever Trial was compiled
into the **Variant APK** by `-t` is what runs. Which is why it is
Variant-agnostic and byte-identical across every Variant of a Session.

Note the third `ActivityTestRule` argument, `false`: do not launch the activity
automatically. The Flutter test runner starts it.

## 5. Gradle

In `android/app/build.gradle.kts`, inside the `android { }` block:

```kotlin
// The androidTest APK is the Bridge the rig's `am instrument` uses to launch a
// Trial. AGP builds it against `debug` unless told otherwise, which drags a
// whole debug app build along and leaves an app-debug.apk next to the
// app-profile.apk the rig actually wants. It also only happens to install
// because Flutter's profile buildType inherits the debug signing key; a real
// signing config would break `am instrument` with a signature mismatch.
testBuildType = "profile"
```

and in `dependencies { }`:

```kotlin
androidTestImplementation("androidx.test:runner:1.5.2")
androidTestImplementation("androidx.test:rules:1.5.0")
androidTestImplementation("androidx.test.ext:junit:1.1.5")
```

This is what makes `./gradlew app:assembleProfileAndroidTest` exist. Without it
the only androidTest task is the debug one, and the pair you build is a
signing accident waiting to happen.

## 6. Check the instrumentation runner name

`session.json` has an `instrumentation_runner` field, and it must match the
runner the app's Android build actually registers. Do not assume the default in
the schema is right for your app — check `testInstrumentationRunner` in
`build.gradle.kts` and the `<instrumentation>` element in any
`src/androidTest/AndroidManifest.xml`, and set the field to what you find.

This is worth two minutes because getting it wrong fails at `am instrument`
time, on the rig, after the upload.

## 7. Prove it works before you rely on it

Run the local `flutter drive` loop (step 4 of `SKILL.md`) and confirm a non-empty
`frames.jsonl` comes back. An app that has never been instrumented has never
proved any of the above; the first Trial you write is also the test of the
scaffolding.

## What you did NOT need

No `traceAction`, no `perf_driver.dart`, no timeline JSON, and no host-side
profiling script. The app records its own frames via
`SchedulerBinding.addTimingsCallback` and writes them to disk. If you find
yourself reaching for the Flutter cookbook's profiling recipe, you are solving a
different problem than this rig solves — and the recipe's approach cannot work
here, because there is no host VM-service connection to hang it from.
