---
name: filiph-flutter-marionette-usage
description: Autonomously drive, inspect, verify, and test Flutter apps using Marionette CLI and Dart Tooling Daemon (DTD). Use when interacting with running Flutter apps, discovering interactive elements, driving taps, gestures, or keyboard input, taking screenshots for visual verification, checking runtime logs, or executing hot-reload test loops.
---

# Flutter Marionette Usage & Verification

Guide for autonomous AI agents to drive, inspect, and visually verify Flutter apps running with `marionette_flutter` via `marionette_cli` and the Dart Tooling Daemon (DTD).

## Core Principles & Quick Start

1. **Target Identification**: Specify the app instance with `-i <appId>` (e.g. `-i dashy`) or connect directly using `--uri <ws-vm-service-uri>`.
2. **Discover Before Acting**: Always run `marionette get-interactive-elements -i <appId>` to see available `ValueKey`s, semantic labels, and coordinates.
3. **Prefer Stable Locators**: Match elements by `--key` first, then `--identifier` (Semantics ID), then `--text`.
4. **Visual Feedback Loop**: Capture screenshots with `--no-open` to inspect visual hierarchy and verify UI changes without opening host GUI viewers.
5. **Fast Edit-Test Loop**: Use `marionette hot-reload -i <appId>` or Dart MCP `hot_reload` after modifying source files.

```bash
# 1. Discover all interactive elements
marionette get-interactive-elements -i dashy

# 2. Tap an element by key or text
marionette tap -i dashy --key checkout_button
marionette tap -i dashy --text "Place order"

# 3. Enter text into input fields
marionette enter-text -i dashy --key search_input --text "Burgers"

# 4. Capture screenshot without blocking tool execution
mkdir -p .tmp/agent
marionette take-screenshots -i dashy -o .tmp/agent/latest.png --no-open
```

---

## Standard Interaction Workflows

### 1. Element Discovery & Hierarchy Inspection

- **List interactive elements** (keys, buttons, inputs, coordinates):
  ```bash
  marionette get-interactive-elements -i <appId>
  ```
- **Inspect complete accessibility / widget hierarchy**:
  ```bash
  marionette hierarchy -i <appId>
  ```

### 2. Tapping & Discrete Gestures

- **Standard Tap**:
  ```bash
  marionette tap -i <appId> --key <element_key>
  marionette tap -i <appId> --text "<semantic_label>"
  marionette tap -i <appId> --identifier "<semantic_identifier>"
  ```
- **Scoped Subtree Tap** (disambiguate duplicate keys in repeated list cards):
  ```bash
  marionette tap -i <appId> --key add_button --ancestor-keys item_card_123
  ```
- **Double Tap, Long Press, Secondary (Right Click) Tap**:
  ```bash
  marionette double-tap -i <appId> --key <element_key>
  marionette long-press -i <appId> --key <element_key>
  marionette secondary-tap -i <appId> --key <element_key>
  ```

### 3. Text Input & Hardware Keyboard Driving

- **Enter Text** (replaces field content or types into focused field):
  ```bash
  marionette enter-text -i <appId> --key <input_key> --text "sample text"
  ```
- **Hardware Key Events & Shortcuts**:
  ```bash
  marionette press-key -i <appId> --key enter
  marionette press-key -i <appId> --key tab
  marionette press-key -i <appId> --key escape
  marionette press-key -i <appId> --key a --modifiers control
  ```

### 4. Scrolling & Swiping Gestures

- **Scroll to Element**:
  ```bash
  marionette scroll-to -i <appId> --key target_item_key
  ```
- **Swipe Directions** (PageViews, Drawers, Sliders, Dismissibles):
  ```bash
  marionette swipe -i <appId> --key carousel_widget --direction left
  marionette swipe -i <appId> --direction up
  ```

### 5. System Navigation & Device Configuration

- **Back Navigation** (Android back / iOS swipe back / GoRouter pop):
  ```bash
  marionette press-back-button -i <appId>
  ```
- **Device Theme & Accessibility Overrides**:
  ```bash
  marionette set-device-config -i <appId> --brightness dark --text-scale 1.5
  ```

### 6. Screenshots & Visual Verification

Always pass `--no-open` to avoid launching host image viewing processes:
```bash
mkdir -p .tmp/agent
marionette take-screenshots -i <appId> -o .tmp/agent/step_1.png --no-open
```

### 7. Code Changes & Hot Reload / Restart

- **Hot Reload** (preserves state after editing widget build methods):
  ```bash
  marionette hot-reload -i <appId>
  ```
- **Hot Restart** (resets state / re-runs `main()`):
  ```bash
  marionette hot-restart -i <appId>
  ```

### 8. Logs & Error Monitoring

- **Retrieve Flutter runtime logs**:
  ```bash
  marionette get-logs -i <appId>
  ```

---

## Detailed References & Playbooks

- **[CLI Reference](references/cli-reference.md)**: Full command catalog, options, exit codes, and modifier syntax.
- **[Task Recipes & Playbooks](references/recipes.md)**: End-to-end recipes for forms, list scrolling, game controls, and hot-reload workflows.
- **[Troubleshooting & Pitfalls](references/troubleshooting.md)**: Resolving connection drops, DTD conflicts, unmatched tap targets, and animation timing issues.
