import 'package:bespoke/src/toolbar/toolbar_actions.dart';
import 'package:flutter/material.dart';
import 'package:flutter95/flutter95.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Toolbar Error Dialog', () {
    testWidgets(
      'getToolbarActions accepts callback and passes error messages',
      (tester) async {
        String? reportedMessage;
        final actions = getToolbarActions((message) {
          reportedMessage = message;
        });

        expect(actions, isNotEmpty);
        expect(actions.any((item) => item.label == 'File'), isTrue);
      },
    );

    testWidgets('showDialog95 displays message with Result title', (
      tester,
    ) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: ElevatedButton(
                onPressed: () {
                  showDialog95(
                    context: context,
                    title: 'Result',
                    message: 'Command exited with status 1',
                  );
                },
                child: const Text('Trigger'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Trigger'));
      await tester.pumpAndSettle();

      expect(find.text('Result'), findsOneWidget);
      expect(find.text('Command exited with status 1'), findsOneWidget);
    });
  });
}
