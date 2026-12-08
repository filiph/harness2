---
name: filiph-flutter-marionette-setup
description: Instrument Flutter apps for autonomous agent driving and visual verification with Marionette. Use when adding Marionette bindings, configuring compile-time gating, instrumenting UI with robust ValueKeys, Semantics labels, and unified tap targets, or adding verification widget tests.
disable-model-invocation: true
---

# Flutter Marionette Setup & Instrumentation

Instrument Flutter apps so autonomous AI agents and automated testing loops can inspect widget hierarchies, drive taps/text entry/gestures via CLI (`marionette_cli`), and capture visual screenshots to disk without consuming tool context or hitting MCP limits.

## Overview & Core Workflow

1. **Add `marionette_flutter`** to dependencies and ensure `marionette_cli` is activated globally.
2. **Initialize `MarionetteBinding`** gated safely behind compile flags or dedicated agent entrypoints so release builds remain unaffected.
3. **Instrument interactive UI components** with predictable `ValueKey`s, accessible `Semantics`, and unified tap targets (avoiding split gesture areas).
4. **Expose custom VM extensions** (`registerMarionetteExtension`) for non-widget canvas/game states if necessary.
5. **Add verification widget tests** confirming keys, semantics labels, and gesture callbacks function reliably.
6. **Pre-flight test with `marionette_cli`** to verify element discoverability.

---

## 1. Dependency Configuration

In `pubspec.yaml`, add `marionette_flutter`:

```yaml
dependencies:
  flutter:
    sdk: flutter
  marionette_flutter: ^0.7.0
```

Ensure the CLI bridge is installed and accessible in your environment:

```bash
dart pub global activate marionette_cli
```

---

## 2. Binding Initialization Patterns

`MarionetteBinding` must be initialized before `runApp`. Choose the pattern that best fits the project architecture:

### Pattern A: In-App Compile Flag Gating (Recommended)

Keep a single `lib/main.dart` entrypoint while enabling the agent bridge in debug mode or via compile-time environment flags.

#### 1. Define compile flags (e.g., `lib/compile_flags.dart`):

```dart
import 'package:flutter/foundation.dart';

/// Enables Marionette agent bridge for automated UI driving and inspection.
const bool kAgentBridgeEnabled = bool.fromEnvironment(
  'enable-agent-bridge',
  defaultValue: kDebugMode,
);
```

#### 2. Initialize in `lib/main.dart`:

```dart
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:marionette_flutter/marionette_flutter.dart';
import 'compile_flags.dart';

void main() async {
  if (!kReleaseMode && kAgentBridgeEnabled) {
    MarionetteBinding.ensureInitialized();
  } else {
    WidgetsFlutterBinding.ensureInitialized();
  }

  runApp(const MyApp());
}
```

**Benefits:**
- Works out of the box with standard `flutter run -d macos` or simulator runs in debug mode.
- Release builds automatically fall back to standard `WidgetsFlutterBinding`.
- Can be disabled explicitly during performance benchmarks with `--dart-define=enable-agent-bridge=false`.

### Pattern B: Dedicated Agent Entrypoint

If project guidelines mandate zero debug bridge code in `lib/main.dart`, isolate initialization into `lib/main_agent.dart`:

```dart
import 'package:marionette_flutter/marionette_flutter.dart';
import 'main.dart' as app;

void main() async {
  MarionetteBinding.ensureInitialized();
  app.main();
}
```

Run with:
```bash
flutter run -t lib/main_agent.dart -d macos
```

---

## 3. UI Instrumentation Best Practices

Agents identify interactive elements either by **`ValueKey`** or **Semantic Text**. Poorly instrumented widgets cause frequent agent misclicks, missed taps, or failed element discovery.

### A. Unified Tap Targets (Prevent Fragmented Gestures)

❌ **Anti-Pattern:** Wrapping only the icon in an `InkWell` / `GestureDetector` while leaving the text label outside, or wrapping icon and text in separate tap handlers. Agent taps on the card background or text label will fail or produce inconsistent behavior.

```dart
// BAD: Only the icon is clickable; tapping text or card background fails.
Column(
  children: [
    InkWell(
      onTap: () => onSelect(item),
      child: Icon(item.icon),
    ),
    Text(item.title),
  ],
)
```

✅ **Pattern:** Wrap the entire visual item (icon, text, padding, card container) in a single `InkWell` or `GestureDetector` with an explicit `ValueKey`.

```dart
// GOOD: Entire card is a single unified tap target with an explicit key.
InkWell(
  key: ValueKey('item_card_${item.id}'),
  borderRadius: BorderRadius.circular(16),
  onTap: () => onSelect(item),
  child: Padding(
    padding: const EdgeInsets.all(8.0),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(item.icon),
        const SizedBox(height: 8),
        Text(item.title),
      ],
    ),
  ),
)
```

### B. Standard Key Naming Conventions

Use predictable, lowercase snake_case hierarchy for `ValueKey` strings:
`"<feature>_<widget_type>_<action_or_id>"`

| Widget Type | Key Convention Pattern | Example |
| :--- | :--- | :--- |
| **Launcher / Navigation Cards** | `<feature>_<target>` | `ValueKey('mini_app_snake')` |
| **Action Buttons** | `<feature>_btn_<action>` | `ValueKey('snake_btn_stop')`, `ValueKey('auth_btn_login')` |
| **Option / Difficulty Selectors** | `<feature>_<group>_<option>` | `ValueKey('snake_difficulty_easy')` |
| **Directional / Game Controls** | `<feature>_ctrl_<direction>` | `ValueKey('snake_ctrl_up')`, `ValueKey('snake_ctrl_down')` |
| **Text Inputs** | `<feature>_input_<field>` | `ValueKey('login_input_email')` |
| **List / Grid Items** | `<feature>_item_<id>` | `ValueKey('food_item_apple')` |

### C. Custom Canvas & Continuous Gesture Widgets (Semantics + Discrete Taps)

Custom painters, Flame game canvases, joysticks, and sliders do not automatically expose interactive child semantics to Marionette.

✅ **Pattern:** Overlay discrete `Semantics` and `GestureDetector` tap areas with `HitTestBehavior.opaque` on cardinal directions, buttons, or canvas hotspots:

```dart
Positioned(
  left: buttonX,
  top: buttonY,
  width: buttonSize,
  height: buttonSize,
  child: Semantics(
    label: 'Up',
    button: true,
    child: GestureDetector(
      key: const ValueKey('snake_ctrl_up'),
      behavior: HitTestBehavior.opaque,
      onTap: () => onDirectionSelected(Direction.up),
      child: const Icon(Icons.arrow_upward),
    ),
  ),
)
```

This enables the agent to discover and trigger the control via either key or semantic text:
```bash
marionette tap -i <appId> --key snake_ctrl_up
# or
marionette tap -i <appId> --text "Up"
```

---

## 4. Custom Marionette Extensions (`registerMarionetteExtension`)

For non-widget runtime state (e.g., querying 2D game coordinates, pausing game loops, or deterministic frame stepping), expose custom extensions over the Dart VM Service:

```dart
import 'dart:developer' as developer;
import 'package:flutter/foundation.dart';

void registerAgentExtensions({required GameEngine engine}) {
  if (kReleaseMode) return;

  developer.registerExtension('ext.agent.getSceneState', (method, parameters) async {
    final stateJson = engine.exportSceneStateJson();
    return developer.ServiceExtensionResponse.result(stateJson);
  });
}
```

---

## 5. Verification Testing Recipes

Always write widget tests to ensure that interactive keys and semantic labels are properly attached and remain unbroken during refactoring.

### Example Widget Test

```dart
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart';
import 'package:my_app/features/home/mini_apps_card.dart';

void main() {
  group('MiniAppsCard Instrumentation Test', () {
    testWidgets('renders mini-app cards with predictable keys and labels', (tester) async {
      await tester.pumpWidget(
        const MaterialApp(home: Scaffold(body: MiniAppsCard())),
      );

      // Verify keys for element discovery
      expect(find.byKey(const ValueKey('mini_app_snake')), findsOneWidget);
      expect(find.byKey(const ValueKey('mini_app_calculator')), findsOneWidget);

      // Verify semantic text discoverability
      expect(find.text('Snake'), findsOneWidget);
      expect(find.text('Calculator'), findsOneWidget);

      // Verify tap interaction
      await tester.tap(find.byKey(const ValueKey('mini_app_snake')));
      await tester.pumpAndSettle();
    });
  });
}
```

---

## 6. Pre-Flight CLI Verification Checklist

After instrumenting an app, run the following verification steps:

```bash
# 1. Discover all interactive elements and keys
marionette get-interactive-elements -i <appId>

# 2. Inspect full semantic hierarchy if needed
marionette hierarchy -i <appId>

# 3. Test tapping an instrumented key
marionette tap -i <appId> --key <element_key>

# 4. Test tapping by semantic label
marionette tap -i <appId> --text "<element_label>"

# 5. Capture a screenshot without opening external OS image viewers
mkdir -p .tmp/agent
marionette take-screenshots -i <appId> -o .tmp/agent/latest.png --no-open
```

---

## Common Pitfalls & Solutions

1. **Multiple Running DTD Apps**: Always supply `-i <appId>` (e.g. `-i dashy`) to Marionette CLI commands if Dart Tooling Daemon (DTD) manages multiple active VM service connections.
2. **Screenshot Popups Blocking Agent**: Always pass `--no-open` to `take-screenshots` so macOS Preview / host image viewers don't steal focus.
3. **Empty Tap Targets on Transparent Containers**: Set `behavior: HitTestBehavior.opaque` on `GestureDetector` widgets wrapping transparent areas or custom canvas layouts.
4. **Dynamic Key Re-generation**: Avoid generating keys with ephemeral random IDs or index counters that change across rebuilds. Use domain-specific IDs or static semantic names.
