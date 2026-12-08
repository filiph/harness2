import 'package:test/test.dart';
import 'package:unsure/src/ast.dart';
import 'package:unsure/src/parser.dart';

void main() {
  test(
    'parsing identical range bounds auto-converts to deterministic NumberNode',
    () {
      final ast = parseString('5~5');
      expect(ast.isStochastic, isFalse);
      expect(ast.root, isA<NumberNode>());
      expect(ast.emit(), 5.0);

      final astInt = parseString('42~42');
      expect(astInt.isStochastic, isFalse);
      expect(astInt.root, isA<NumberNode>());
      expect(astInt.emit(), 42.0);
    },
  );
}
