In `lib/src/ast.dart`, formulas and sub-expressions that are provably deterministic are currently marked as stochastic (`isStochastic == true`), which causes unnecessary Monte Carlo sampling and crashes when rendering histograms for deterministic single-number outputs (such as `0 * 1~2` or `5~5`).

Update `lib/src/ast.dart`:
1. `RangeNode`: `isStochastic` should be `range.minimum != range.maximum`.
2. `NormalDistributionNode`: `isStochastic` should be `range.standardDeviation != 0`.
3. `ConstantMultipleNode`: `isStochastic` should be `k != 0 && a.isStochastic`. When `k == 0`, `emit()` should return `0`.
4. `MultiplicationNode`: `isStochastic` should be `false` if either operand is non-stochastic and evaluates to `0`. When emitting, if an operand is non-stochastic with value `0`, return `0` without evaluating the other side.
5. `DivisionNode`: `isStochastic` should be `false` if the numerator is non-stochastic and evaluates to `0`. When emitting, if the numerator is non-stochastic with value `0`, return `0`.
6. `MathPowerNode`:
   - If the exponent is non-stochastic with value `0`, it is not stochastic and emits `1`.
   - If the base is non-stochastic with value `1`, it is not stochastic and emits `1`.
   - If the base is non-stochastic with value `0`, it is not stochastic and emits `0`.
7. In `bin/unsure.dart`: when formatting a non-stochastic formula whose value is `0`, initialize `Formatter` with `[0.0, 1.0]` instead of multiplying by `0.95`/`1.05`.

Ensure all tests pass and static analysis (`dart analyze`) passes cleanly without warnings or errors.
