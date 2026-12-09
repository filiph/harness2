import 'package:flutter_test/flutter_test.dart';
import 'package:giant_robot/game/ai/behaviors/defensive_point.dart';
import 'package:giant_robot/game/entity/complex_entity.dart';
import 'package:giant_robot/game/entity/components/faction.dart';
import 'package:vector_math/vector_math.dart';

void main() {
  test('unmounted ComplexEntity allows pre-mount AI blackboard configuration without crash', () {
    final entity = ComplexEntity(isLabeled: false);
    final point = DefensivePoint(
      factionId: FactionId.order,
      defendersNeeded: 2,
      position: Vector2.zero(),
      createdAt: Duration.zero,
    );

    point.enlist(entity);
    entity.ai.blackboard.defensivePoint = point;

    expect(entity.ai.blackboard.defensivePoint, equals(point));
    expect(point.defenders, contains(entity));
  });
}
