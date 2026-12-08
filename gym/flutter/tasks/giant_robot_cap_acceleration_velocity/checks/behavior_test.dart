import 'package:flame_test/flame_test.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:giant_robot/game/entity/prototypes/player.dart';
import 'package:giant_robot/game/game.dart';
import 'package:giant_robot/game/levels/scripted_event.dart';
import 'package:giant_robot/game/levels/sector_customization.dart';
import 'package:giant_robot/game/levels/sector_definition.dart';
import 'package:giant_robot/game/map/game_map.dart';
import 'package:giant_robot/game/physics/movement_physics.dart';
import 'package:giant_robot/modding/config.generated.dart';
import 'package:giant_robot/run/loadout/player_loadout.dart';
import 'package:giant_robot/run/run_map/run_map_point.dart';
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

  testWithGame<GiantRobotGame>(
    'movementPhysics caps displacement to Config.physicsMaxSpeed when acceleration is huge',
    () => GiantRobotGame(minimal),
    (game) async {
      final player = game.player;
      player.velocity.setZero();
      player.acceleration.setValues(100000.0, 0.0);
      final initialX = player.position.x;

      movementPhysics(entity: player, dt: 1.0, game: game);

      final delta = player.position.x - initialX;
      expect(delta, closeTo(Config.physicsMaxSpeed, 0.001));
    },
  );
}
