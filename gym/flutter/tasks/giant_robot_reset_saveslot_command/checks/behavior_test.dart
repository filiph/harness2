import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:giant_robot/console/commands/saveslot.dart';
import 'package:giant_robot/console/console.dart';
import 'package:giant_robot/console/console_record.dart';
import 'package:giant_robot/key_binding/key_bindings_provider.dart';
import 'package:giant_robot/key_binding/mouse_settings.dart';
import 'package:giant_robot/run/techtree/tech.dart';
import 'package:giant_robot/settings/dynamic_options.dart';
import 'package:giant_robot/settings/save_slot.dart';
import 'package:giant_robot/settings/settings_controller.dart';
import 'package:giant_robot/util/percentage.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('SaveSlotConcreteCommand reset', () {
    late Console console;
    late _ManualSettingsController settings;
    late ConsoleCommandRunner runner;

    setUp(() {
      console = Console();
      settings = _ManualSettingsController();
      console.attachSettings(settings);
      runner = ConsoleCommandRunner(console)
        ..addCommand(SaveSlotConcreteCommand());
    });

    tearDown(() {
      console.dispose();
      settings.saveSlot.dispose();
    });

    test('reset clears save slot state and reports confirmation', () async {
      settings.saveSlot
        ..awardHumansRescued(7)
        ..markBriefingAsSeen(123)
        ..markDreamAsSeen(456);

      await runner.run(['saveslot', 'reset']);

      expect(settings.saveSlot.totalHumansRescued, 0);
      expect(settings.saveSlot.seenBriefings, isEmpty);
      expect(settings.saveSlot.seenDreams, isEmpty);
      expect(settings.saveSlot.unlockedTech, {Tech.initial});
      expect(settings.saveSlot.currentRun, isNull);
      expect(
        console.records.view.whereType<CommandOutputRecord>().map(
          (r) => r.toString(),
        ),
        contains('SaveSlot has been reset.'),
      );
    });
  });
}

class _ManualSettingsController implements SettingsController {
  @override
  final ValueNotifier<bool> audioOn = ValueNotifier(true);

  @override
  final ValueNotifier<Percentage> audioVolume = ValueNotifier(
    SettingsController.defaultAudioVolume,
  );

  @override
  final ValueNotifier<Percentage> cameraShake = ValueNotifier(
    SettingsController.defaultCameraShake,
  );

  @override
  final ValueNotifier<bool> fullscreen = ValueNotifier(true);

  @override
  final KeyBindingsProvider keyBindingsProvider = KeyBindingsProvider();

  @override
  final ValueNotifier<bool?> modsOn = ValueNotifier(false);

  @override
  final MouseSettings mouseSettings = MouseSettings();

  @override
  final ValueNotifier<bool> musicOn = ValueNotifier(true);

  @override
  final ValueNotifier<Percentage> musicVolume = ValueNotifier(
    SettingsController.defaultMusicVolume,
  );

  @override
  final DynamicOptions options = DynamicOptions();

  @override
  final SaveSlot saveSlot = SaveSlot();

  @override
  final ValueNotifier<bool> soundsOn = ValueNotifier(true);

  @override
  final ValueNotifier<Percentage> soundsVolume = ValueNotifier(
    SettingsController.defaultSoundsVolume,
  );

  @override
  Future<void> get initialized => Future.value();

  @override
  Future<void> maybeLoadBug() async {}
}
