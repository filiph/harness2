In `lib/src/news/news.dart`, when the `fetchNewsProvider` state is `AsyncError`, `NewsView` currently returns an `ErrorWidget('Error: $error')`, which renders a harsh error box that overtakes the entire screen area.

Update the `AsyncError` branch of the pattern matching switch in `NewsView` to return a `Text` widget displaying `'Error: $error'` styled with red text (`style: TextStyle(color: Colors.red)`), instead of an `ErrorWidget`. Ensure `package:flutter/material.dart` is imported for `Colors.red`.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
