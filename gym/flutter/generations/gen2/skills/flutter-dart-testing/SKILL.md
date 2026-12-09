---
name: flutter-dart-testing
description: Practitioner checklist and patterns for locating, running, updating, and adding idiomatic Dart, Flutter, and Flame unit and widget tests covering nominal and null/fallback paths, boundaries, clamping, combined interactions, coupled UI surfaces, ancestor scaffolding, and lifecycle disposal.
---

# Flutter & Dart Testing Contract

Use this checklist whenever verifying a behavioral, assertion, or UI change, updating superseded test expectations, or adding new Dart, Flutter, or Flame unit or widget tests.

## 1. Locate Controlling Sources & Match Repository Conventions
- Search `test/` for files mirroring `lib/<path>.dart` (`test/<path>_test.dart` or feature directories) and for references to every modified symbol, widget, enum, or constant.
- If no test names the edited symbol directly, trace one hop up to its caller(s) (parent widget, state class, controller, service, or `update(dt)` hook) and inspect sibling tests in the same feature directory.
- Inspect `pubspec.yaml` and `analysis_options.yaml` before writing test code:
  - **Runner & imports**: use `package:flutter_test/flutter_test.dart` (`flutter test`) when `pubspec.yaml` depends on `sdk: flutter`, and `package:test/test.dart` (`dart test`) for pure Dart packages (prefix with `fvm` if `.fvmrc`/`.fvm/` exists).
  - **Packages & test doubles**: reuse fakes, builders, and packages already declared in `pubspec.yaml` (e.g., `provider`, `flame_test`, `collection` for `singleWhereOrNull`) rather than introducing new dependencies or mocking libraries.
  - **Target type APIs & mutability**: before writing a new test, inspect constructor signatures and field declarations on tested types to verify whether fields are assignable setters or `final` mutable buffers (e.g., `final Vector2` mutated via `.setValues`/`.setFrom`) rather than guessing cascade setters.
  - **Analyzer parity**: satisfy the exact same `analysis_options.yaml` strict flags (`strict-casts`, `strict-inference`, `strict-raw-types`) and lints (`always_use_package_imports`, `directives_ordering`, `unawaited_futures`) in `test/` as in `lib/`.

## 2. Trace Ancestor & Inherited Dependencies for Widget Tests
- Before calling `tester.pumpWidget(...)`, trace every `context.watch<T>()`, `context.read<T>()`, `InheritedWidget`, `MediaQuery`, `Directionality`, `DefaultTextStyle`, and `TickerProvider` lookup—plus `initState`, `didChangeDependencies`, and `dispose` hooks—across both the target widget AND its private child widgets.
- Reuse existing provider wrappers (e.g., `Provider`, `ChangeNotifierProvider`, `MultiProvider`) and minimal scaffolding matching peer widget tests in the repository (`MaterialApp` or `Directionality` + `Scaffold`) rather than guessing or omitting required ancestors.
- **Initial-state vs. live-transition animations**: Check `initState` and `didChangeDependencies` of the target `State` for fast-forward branches (e.g., setting `_controller.value = 1.0` when mounted already in the target state). When an animation starts only on a live transition, mount the widget in the pre-transition state first and trigger the async transition inside `testWidgets`.
- **Scope finders in multi-layer trees**: `MaterialApp`, routes, and `Stack` layers introduce extra `FadeTransition`, `ScaleTransition`, `AnimatedBuilder`, and `Text` widgets. Avoid bare `tester.widget<T>(find.byType(T))` or unscoped `find.ancestor(...)` (which throw `Bad state: Too many elements`); scope with `Key`, `find.descendant(...)`, or `find.ancestor(of: ..., matching: ...).first`.

## 3. Behavioral, Boundary & UI Coverage Matrix
Before finishing tests for changed logic, confirm coverage of each applicable case:
- **Nominal & default/null/fallback paths**: verify both the enabled/populated behavior and the `null`/default/disabled fallback behavior. When string normalization or formatting (e.g., `.toUpperCase()`, `.trim()`) applies, pass mixed-case or lowercase inputs when feasible to prove normalization executes.
- **Exact boundaries & clamping**: assert behavior at exact thresholds (`== limit` or `== t`), strictly inside bounds (`< limit`), and overflow/underflow clamping (`> max`, `< min`). For vector or geometric clamping (`scaleTo`, `clamp`), assert **both** resulting magnitude (`closeTo(limit, eps)`) and preserved direction, plus zero-vector or zero-denominator safety when applicable.
- **Combined / concurrent interactions**: when a cap, collision guard, or rule governs multiple terms or options, test both single-term triggers and **simultaneous** multi-option/multi-term combinations to prove they coexist cleanly without overwriting each other or tripping assertions.
- **Coupled UI surfaces (rendered text + hover/tooltip/callbacks)**: when a single computed value feeds both visible `Text` and an interactive surface (`MouseRegion.onHover`/`onExit`, `Tooltip`, help notifier, `Semantics`), assert BOTH in `testWidgets`:
  1. Rendered output via `find.text(...)` or `tester.widget<Text>(...)`.
  2. Hover/exit or interactive side effects:
     ```dart
     final gesture = await tester.createGesture(kind: PointerDeviceKind.mouse);
     addTearDown(gesture.removePointer);
     await gesture.addPointer(location: Offset.zero);
     await gesture.moveTo(tester.getCenter(targetFinder));
     await tester.pump();
     ```
     If a full-area overlay or sibling `CustomPaint` in a `Stack` absorbs synthetic pointer hit-testing, verify the target `MouseRegion`'s `onHover`/`onExit` callback directly via `tester.widget<MouseRegion>(...)`.
- **Runtime `assert(...)` & derived state**: remember `dart analyze` never executes `assert(...)`—run tests (which execute with assertions enabled) to prove valid default and combined states do not throw `AssertionError`, use `throwsA(isA<AssertionError>())` when explicitly testing invalid states, and confirm coupled derived fields and immutability stay intact.
- **Superseded existing tests**: when a requested change moves an assignment or updates a contract, update broken hardcoded expectations to the new contract without deleting or weakening behavioral assertions (e.g., query by predicate via `singleWhereOrNull` when checking presence rather than a brittle index).

## 4. Lifecycle, Async, Simulation & Animation Hygiene
- **Cancel timers before `testWidgets` returns**: in `testWidgets`, `group`-level `tearDown(...)` runs **after** `AutomatedTestWidgetsFlutterBinding.postTest` (`!timersPending`). Whenever a test or mounted widget starts a `Timer` (directly or via a ViewModel/service), unmount the widget tree (`await tester.pumpWidget(const SizedBox())`) and cancel/dispose the timer-owning resource **inside the `testWidgets` body** (guard `tearDown` against double-dispose unless `dispose()` is idempotent).
- **Dispose resources & satisfy `leak_tracker`**: register `addTearDown(...)` *inside* `testWidgets` for non-timer `ChangeNotifier`, `ValueNotifier`, `AnimationController`, `StreamSubscription`, and `TestGesture` (`gesture.removePointer`) instances. Check `test/flutter_test_config.dart` for `LeakTesting.enable()`: when enabled, ensure widgets/controllers dispose cleanly so `leak_tracker` reports zero `notDisposed` objects.
- **Zone-aligned `Completer`s in `testWidgets`**: instantiate `Completer`s lazily on method call or inside the `testWidgets` body—never eagerly in `setUp()`—so async callbacks stay in `testWidgets`'s `FakeAsync` zone and advance cleanly on `tester.pump(...)`.
- **Deterministic time & floats**: prefer `package:fake_async/fake_async.dart` (`FakeAsync().run(...)`) or explicit `dt` stepping over real-time `Future.delayed`, and use `closeTo(expected, tolerance)` for floating-point checks.
- **Repeating animations & periodic timers**: use `tester.pump()` or bounded `tester.pump(duration)` instead of `tester.pumpAndSettle()` (which times out).
- **Flame game tests**: use the repository's existing game-test harness (e.g., `testWithGame`, `await game.ready()` before stepping `dt` or asserting state, or `tester.runAsync` when asset loading is needed inside `testWidgets`).
- **Never leak unawaited futures**: `await` async operations that assert state or may throw; wrap intentional fire-and-forget calls with `unawaited(...)` only when cleanup is deterministic.

## 5. Pre-Finish Consistency Check
1. Format any newly created test file (`dart format <new_test_file>`) before running tests and verification so formatting does not trigger a second pass (for existing files, preview `dart format --output=show <file> | diff -u <file> -` first).
2. Execute every added or modified test file plus existing tests referencing the changed symbols/callers via `python3 <harness>/scripts/dart_test.py <files>` (never piping through `head`/`tail`, redirecting to `/tmp`, or masking exit codes behind `; sed ...`) and confirm all pass cleanly.
3. Run `python3 <harness>/scripts/dart_verify.py` (at its listed path) to confirm 0 `error`s and 0 `warning`s package-wide and 0 diagnostics of any severity in every modified or added `lib/` and `test/` file.
