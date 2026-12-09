import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:giant_robot/run/run_map/run_map_screen.dart';
import 'package:giant_robot/run/run_start_screen.dart';
import 'package:giant_robot/settings/save_slot.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets(
    'RunStartScreen initializes run loadout immediately without suspending on pushReplacementNamed',
    (tester) async {
      final saveSlot = SaveSlot();

      await tester.pumpWidget(
        MaterialApp(
          home: Provider<SaveSlot>.value(
            value: saveSlot,
            child: const RunStartScreen(),
          ),
          routes: {
            RunMapScreen.routeName: (context) =>
                const Scaffold(body: Text('RunMap')),
          },
        ),
      );

      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(saveSlot.currentRun, isNotNull);
    },
  );
}
