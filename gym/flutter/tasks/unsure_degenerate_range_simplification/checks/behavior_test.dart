import 'package:test/test.dart';
import 'package:unsure/unsure.dart';

void main() {
  group('provably deterministic terms', () {
    final parser = FormulaParser();

    test('multiplication with zero is deterministic (0 * range)', () {
      final formula = parser.parseString('0 * 1~2');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 0);
    });

    test('multiplication with zero is deterministic (range * 0)', () {
      final formula = parser.parseString('12~15 * 0');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 0);
    });

    test('power with base 1 is deterministic (1 ^ range)', () {
      final formula = parser.parseString('1 ^ 1~2');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 1);
    });

    test('power with exponent 0 is deterministic (range ^ 0)', () {
      final formula = parser.parseString('(2~5) ^ 0');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 1);
    });

    test('division with numerator 0 is deterministic (0 / range)', () {
      final formula = parser.parseString('0 / 1~2');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 0);
    });

    test('degenerate range N~N is deterministic', () {
      final formula = parser.parseString('5~5');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 5);
    });

    test('degenerate normal distribution N+-0 is deterministic', () {
      final formula = parser.parseString('5+-0');
      expect(formula.isStochastic, isFalse);
      expect(formula.emit(), 5);
    });
  });
}
