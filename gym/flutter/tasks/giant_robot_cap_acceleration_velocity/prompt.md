In `lib/game/physics/movement_physics.dart`, `movementPhysics` caps `entity.velocity` to `Config.physicsMaxSpeed`. However, the position integration step adds acceleration directly:
```dart
entity.position
  ..add(entity.velocity * dt)
  ..add(entity.acceleration * dt * dt * 0.5);
```
If an entity receives a sudden, massive acceleration, this acceleration-derived displacement can move the entity further than `Config.physicsMaxSpeed` in a single tick, bypassing the physics speed limit.

Update `movementPhysics` in `lib/game/physics/movement_physics.dart`:
1. Calculate the intended displacement step vector from velocity and acceleration (`velocity * dt + acceleration * dt * dt * 0.5`).
2. If the length squared of this displacement vector exceeds `speedLimit * speedLimit` (where `speedLimit = Config.physicsMaxSpeed`), scale it down to `speedLimit` using `scaleTo(speedLimit)` before adding it to `entity.position`.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
