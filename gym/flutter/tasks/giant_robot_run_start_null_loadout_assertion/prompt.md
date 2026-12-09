In `lib/run/run_start_screen.dart`, `_RunStartScreenState._initializeRun` currently awaits `Navigator.pushReplacementNamed(context, RunMapScreen.routeName)`. Because awaiting navigation suspends execution until `RunMapScreen` is popped from the stack (e.g. when finishing a run), the subsequent code attempts to read `saveSlot.currentRun?.playerLoadout` after `currentRun` has already been cleared, causing an assertion failure:
`"Initial loadout must be set at this point."`

Update `_RunStartScreenState._initializeRun` in `lib/run/run_start_screen.dart`:
1. Record progression analytics and inspect `initialLoadout` immediately after `saveSlot.startRun()`.
2. Do not await `Navigator.pushReplacementNamed`; instead, check `if (!mounted) return;` and dispatch the navigation using `unawaited(Navigator.pushReplacementNamed(context, RunMapScreen.routeName))`. Ensure `dart:async` is imported for `unawaited`.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
