In `lib/src/formatter.dart`, large numbers (e.g. `12125` or `1000`) are formatted without thousands grouping separators.

Update `lib/src/formatter.dart`:
1. Implement a top-level `@visibleForTesting String addThousandsSeparator(String number)` function:
   - For an input string representation of an integer or decimal number, insert comma `,` separators every 3 digits before the decimal point (e.g., `'125'` -> `'125'`, `'-1255'` -> `'-1,255'`, `'12125'` -> `'12,125'`, `'12125.99'` -> `'12,125.99'`).
2. Integrate `addThousandsSeparator`:
   - Wrap results of numeric formatting in `_precisions` (such as `(n) => addThousandsSeparator(n.round().toString())`, `(n) => addThousandsSeparator(n.toStringAsFixed(1))`, etc.).
   - Wrap return values of `_divide` and `_quantize` with `addThousandsSeparator`.
   - In `Formatter.formatFunction` error calculation, strip commas when parsing back: `precision.parseBack(r.replaceAll(',', ''))`.
3. Ensure existing tests in `test/formatter_test.dart` and `test/calculation_test.dart` pass and are updated where formatted numbers now contain comma separators (e.g. `'1,000'` instead of `'1000'`).

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
