import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hooks_riverpod/hooks_riverpod.dart';
import 'package:wnews/wnews.dart';
import 'package:bespoke/src/news/news.dart';

void main() {
  testWidgets(
    'NewsView renders red Text instead of ErrorWidget on AsyncError',
    (tester) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            fetchNewsProvider.overrideWith(
              (ref) =>
                  Future<List<NewsItem>>.error(Exception('Network timeout')),
            ),
          ],
          child: const MaterialApp(home: Scaffold(body: NewsView())),
        ),
      );

      // Pump to settle the async error
      await tester.pumpAndSettle();

      expect(find.byType(ErrorWidget), findsNothing);
      final textFinder = find.text('Error: Exception: Network timeout');
      expect(textFinder, findsOneWidget);

      final textWidget = tester.widget<Text>(textFinder);
      expect(textWidget.style?.color, Colors.red);
    },
  );
}
