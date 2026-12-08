import 'package:flutter_test/flutter_test.dart';
import 'package:giant_robot/run/hardpoint.dart';
import 'package:giant_robot/run/loadout/player_loadout.dart';
import 'package:giant_robot/run/run_state.dart';
import 'package:giant_robot/run/subsystem_definition.dart';
import 'package:giant_robot/run/tech.dart';

void main() {
  test('RunState allows simultaneous deepfake, turretDeployer, and mineLayer techs without collision', () {
    final state = RunState(startingLoadout: PlayerLoadout.defaultStarting());

    // Add all three conflicting techs
    state.addTech(Tech.deepfake);
    state.addTech(Tech.turretDeployer);
    state.addTech(Tech.mineLayer);

    final installed = state.playerLoadout.installed;
    expect(installed.containsKey(upperRightTorsoHardpoint.id.value), isTrue);
    expect(installed[upperRightTorsoHardpoint.id.value]?.id, 'hack_d1');

    expect(installed.containsKey(upperCentralTorsoHardpoint.id.value), isTrue);
    expect(installed[upperCentralTorsoHardpoint.id.value]?.id, 'deploy_d1');

    expect(installed.containsKey(lowerCentralTorsoHardpoint.id.value), isTrue);
    expect(installed[lowerCentralTorsoHardpoint.id.value]?.id, 'deploy_m1');
  });
}
