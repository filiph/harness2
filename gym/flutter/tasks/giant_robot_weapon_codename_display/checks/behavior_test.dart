import 'package:flame_test/flame_test.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:giant_robot/game/combat/weapons_list.dart';
import 'package:giant_robot/game/entity/prototypes/player.dart';
import 'package:giant_robot/game/game.dart';
import 'package:giant_robot/game/levels/scripted_event.dart';
import 'package:giant_robot/game/levels/sector_customization.dart';
import 'package:giant_robot/game/levels/sector_definition.dart';
import 'package:giant_robot/game/map/game_map.dart';
import 'package:giant_robot/game/ui/player_info/weapons_info_table.dart';
import 'package:giant_robot/run/loadout/player_loadout.dart';
import 'package:giant_robot/run/run_map/run_map_point.dart';
import 'package:giant_robot/style/size_factor.dart';
import 'package:giant_robot/util/probability.dart';
import 'package:vector_math/vector_math.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  const dummyMapPoint = RunMapPoint(
    0,
    0,
    LevelObjectiveType.exfil,
    Probability.compileTime(0),
    level: 1,
    key: MapPointKey(0),
    levelDirectory: 'assets/maps/demo_mission',
    transform: SectorTransform.none,
  );

  final minimal = SectorDefinition(
    name: null,
    appliedCustomization: SectorCustomization(
      point: dummyMapPoint,
      runState: null,
      playerLoadout: PlayerLoadout.defaultStarting(),
      enemyUnitBudgetOverride: 0,
    ),
    map: await GameMap.generateEmpty(),
    playerAtStart: () =>
        createPlayer(PlayerLoadout.defaultStarting())
          ..position = Vector2(100, 100),
    objective: LevelObjectiveType.scripted,
    scriptedEvents: {
      ScriptedEvent(
        key: 'bogus',
        prerequisite: (context) => false,
        consequence: (context) {},
      ),
    },
    startingEntities: [],
    overlaysEnabled: false,
  );

  testWidgets(
    'WeaponsInfoTable displays uppercase codename and version for weapons with subsystemDefinition',
    (tester) async {
      final game = GiantRobotGame(minimal);
      final player = createPlayer(PlayerLoadout.defaultStarting());
      final weaponsList = WeaponsList.newForEntity(player);
      final firstDirect = weaponsList.getDirect().first;
      final def = firstDirect.part.subsystemDefinition!;
      final expectedLabel =
          '${def.codename.toUpperCase()} ${def.versionLabel.toUpperCase()}';

      await tester.pumpWidget(
        Provider<SizeFactor>.value(
          value: const SizeFactor(1.0),
          child: MaterialApp(
            home: Scaffold(body: WeaponsInfoTable(weaponsList, game: game)),
          ),
        ),
      );

      expect(find.text(expectedLabel), findsOneWidget);
    },
  );
}
