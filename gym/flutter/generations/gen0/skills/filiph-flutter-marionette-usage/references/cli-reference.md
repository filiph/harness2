# Marionette CLI Reference

Comprehensive reference for Marionette CLI commands, parameters, and flags.

---

## Global Options

| Flag | Description | Default |
| :--- | :--- | :--- |
| `-i, --instance <name>` | Target registered app instance name (e.g. `-i dashy`). | None |
| `--uri <ws-uri>` | VM service WebSocket URI (e.g. `ws://127.0.0.1:8181/ws`). Bypasses registry. | None |
| `--timeout <sec>` | Connection timeout in seconds. | `5` |
| `--session <title>` | Session directory title logged under `.marionette/sessions/`. | Untitled |
| `--session-dir <dir>` | Base directory for `.marionette/sessions/`. | Current dir |

---

## Element Selectors

Most interactive commands accept one of the following selector arguments:

| Option | Description | Example |
| :--- | :--- | :--- |
| `--key <key>` | Match widget by explicit `ValueKey` string. | `--key checkout_button` |
| `--identifier <id>` | Match widget by semantic accessibility identifier. | `--identifier primary_cta` |
| `--text <label>` | Match widget by visible or semantic label. | `--text "Place order"` |
| `--type <WidgetType>` | Match widget by Flutter runtime type name. | `--type ElevatedButton` |
| `--coordinates <x,y>` | Tap directly at specific global pixel coordinates. | `--coordinates 180,320` |
| `--ancestor-keys <key>` | Scope search to a subtree whose ancestor has this key. Repeatable for nested scopes. | `--ancestor-keys item_card_1` |

---

## Command Catalog

### 1. UI Inspection

#### `get-interactive-elements`
Lists interactive widgets currently mounted in the UI tree, including their keys, semantics, roles, and global bounding boxes.
```bash
marionette get-interactive-elements -i <appId>
```

#### `hierarchy`
Dumps the complete semantic accessibility hierarchy of the running Flutter app.
```bash
marionette hierarchy -i <appId>
```

---

### 2. Taps & Gestures

#### `tap`
Taps an element.
```bash
marionette tap -i <appId> --key <key>
marionette tap -i <appId> --text "<text>"
marionette tap -i <appId> --coordinates 100,200
```

#### `double-tap`
Performs a double-tap gesture.
```bash
marionette double-tap -i <appId> --key <key>
```

#### `long-press`
Performs a long-press gesture (useful for context menus and drag triggers).
```bash
marionette long-press -i <appId> --key <key>
```

#### `secondary-tap`
Performs a right-click / secondary tap (desktop only, triggers `onSecondaryTap`).
```bash
marionette secondary-tap -i <appId> --key <key>
```

#### `scroll-to`
Scrolls parent scrollable until target widget is rendered and visible on screen.
```bash
marionette scroll-to -i <appId> --key target_item_key
```

#### `swipe`
Drags/swipes on an element or screen in a specified cardinal direction.
```bash
marionette swipe -i <appId> --key <key> --direction left
marionette swipe -i <appId> --direction up
```
*Directions*: `up`, `down`, `left`, `right`.

#### `pinch-zoom`
Simulates pinch-to-zoom on an element.
```bash
marionette pinch-zoom -i <appId> --key map_view --scale 1.5
```

---

### 3. Text & Keyboard

#### `enter-text`
Focuses the target text field, clears existing contents, and inputs the specified text string.
```bash
marionette enter-text -i <appId> --key <input_key> --text "Hello world"
```

#### `press-key`
Emits real keyboard events (unlike `enter-text`) to focused elements.
```bash
# Submit or dismiss forms
marionette press-key -i <appId> --key enter
marionette press-key -i <appId> --key escape
marionette press-key -i <appId> --key tab

# Keyboard shortcuts with modifiers
marionette press-key -i <appId> --key a --modifiers control
marionette press-key -i <appId> --key z --modifiers meta,shift
```
*Modifiers*: `control`, `shift`, `alt`, `meta`.

#### `press-back-button`
Simulates hardware back button or platform pop navigation.
```bash
marionette press-back-button -i <appId>
```

---

### 4. Visual Verification & Logs

#### `take-screenshots`
Captures the app frame and saves it to a PNG file.
```bash
marionette take-screenshots -i <appId> -o .tmp/agent/screenshot.png --no-open
```
*Critical Flag*: Always supply `--no-open` in agent automated loops.

#### `get-logs`
Fetches standard logging output captured by the Flutter app runtime.
```bash
marionette get-logs -i <appId>
```

---

### 5. App Lifecycle & Fast Iteration

#### `hot-reload`
Triggers hot reload over the VM service without destroying runtime widget state.
```bash
marionette hot-reload -i <appId>
```

#### `hot-restart`
Triggers full state reset and restarts `main()`.
```bash
marionette hot-restart -i <appId>
```

#### `set-device-config`
Overrides environment and accessibility settings on the fly.
```bash
marionette set-device-config -i <appId> --brightness dark
marionette set-device-config -i <appId> --text-scale 1.25
marionette set-device-config -i <appId> --bold-text
```

---

### 6. Instance Management & Health

| Command | Purpose | Example |
| :--- | :--- | :--- |
| `doctor` | Tests connectivity to all registered apps | `marionette doctor` |
| `list` | Lists all registered instances | `marionette list` |
| `register <name> <uri>` | Registers a named VM service WebSocket URI | `marionette register dashy ws://127.0.0.1:8181/ws` |
| `unregister <name>` | Unregisters a named instance | `marionette unregister dashy` |

---

## Exit Codes

- `0`: Success.
- `1`: Operation error (element not found, tap failed, timeout).
- `64`: Command-line usage error (invalid flags or missing arguments).
