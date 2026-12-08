# Marionette Troubleshooting & Common Pitfalls

Practical solutions for common edge cases, connection problems, and element targeting friction when driving Flutter apps with Marionette.

---

## 1. Multiple Connected Apps & Instance Resolution

### Issue
When multiple Flutter apps or background processes are running with DTD, Marionette commands without `-i` may fail with ambiguity errors or target the wrong app instance.

### Solution
- Always pass `-i <appId>` (e.g. `-i dashy`).
- To check which instances are registered and healthy:
  ```bash
  marionette list
  marionette doctor
  ```
- Alternatively, connect directly to the specific VM Service WebSocket URI:
  ```bash
  marionette --uri ws://127.0.0.1:8181/ws get-interactive-elements
  ```

---

## 2. Element Not Found (Tap / Text Errors)

### Common Causes & Fixes

1. **IconButton with only `tooltip` or icon font**:
   - `IconButton(icon: Icon(Symbols.add), tooltip: 'Add')` does not expose an accessible text node to `marionette tap --text "Add"`.
   - **Fix**: Use `--key` locator (e.g., `--key add_button`), or wrap the widget in `Semantics(label: 'Add', button: true)`.

2. **Element off-screen in long scrollable list**:
   - Flutter lazily builds list views; off-screen items are not mounted in the widget tree.
   - **Fix**: Run `marionette scroll-to -i <appId> --key <target_key>` before tapping.

3. **Duplicate keys in repeated card items**:
   - Tapping `--key counter_add` fails when multiple cards render identical button keys.
   - **Fix**: Use `--ancestor-keys <card_key>` to scope the search to the specific item:
     ```bash
     marionette tap -i <appId> --key counter_add --ancestor-keys item_card_42
     ```

---

## 3. Host Focus Theft on Screenshots

### Issue
Calling `marionette take-screenshots` without `--no-open` opens macOS Preview or Linux image viewers, stealing OS focus and interrupting headless automation.

### Solution
Always append `--no-open`:
```bash
marionette take-screenshots -i <appId> -o .tmp/agent/screenshot.png --no-open
```

---

## 4. Animation Timing & Asynchronous Transitions

### Issue
A tap immediately following a page navigation or modal transition fails because the destination route animation is still running.

### Solution
- Allow the transition animation to settle by inserting a brief 1–2 second sleep before querying elements:
  ```bash
  marionette tap -i <appId> --key checkout_button
  sleep 2
  marionette get-interactive-elements -i <appId>
  ```

---

## 5. Stale WebSocket or App Crash Recovery

### Issue
A command returns a connection failure exit code (`1`) or WebSocket timeout.

### Solution
1. Verify the app is still alive:
   ```bash
   marionette doctor
   ```
2. Retrieve recent crash or uncaught exception logs:
   ```bash
   marionette get-logs -i <appId>
   ```
3. If the app stopped or restarted on a new port, re-register or run `flutter run` again.
