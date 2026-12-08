In `lib/src/parser.dart`, defining a range with identical bounds (such as `1~1` or `5~5`) creates a stochastic `RangeNode`, which unnecessarily undergoes random sampling even though both endpoints are identical.

Update the `~` (range) operator handler in `lib/src/parser.dart`:
1. Check if the emitted values of the two bounds (`aValue` and `bValue`) are equal (`aValue == bValue`).
2. If they are equal, auto-convert the range by returning a `NumberNode(aValue)` instead of a `RangeNode`.
3. If they are not equal, construct and return `RangeNode(Range(aValue, bValue))` as before.

Ensure that all existing tests in `test/parser_test.dart` and `test/calculation_test.dart` pass and that static analysis (`dart analyze`) passes cleanly without warnings or errors.
