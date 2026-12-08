import 'package:test/test.dart';
import 'package:unsure/src/formatter.dart';

void main() {
  group('thousands separator formatting', () {
    test('addThousandsSeparator handles various numbers', () {
      expect(addThousandsSeparator('125'), '125');
      expect(addThousandsSeparator('-1255'), '-1,255');
      expect(addThousandsSeparator('12125'), '12,125');
      expect(addThousandsSeparator('12125.99'), '12,125.99');
      expect(addThousandsSeparator('1000000'), '1,000,000');
    });

    test('Formatter formats numbers with thousands separators', () {
      final formatter = Formatter([1000.1, 1001.1]);
      expect(formatter.format(1000.1), '1,000');
      expect(formatter.format(1001.1), '1,001');

      final formatterLarge = Formatter([10000, 5000, 5020, 0.0001]);
      expect(formatterLarge.format(10000), '10,000');
      expect(formatterLarge.format(5000), '5,000');
      expect(formatterLarge.format(5020), '5,020');
    });
  });
}
