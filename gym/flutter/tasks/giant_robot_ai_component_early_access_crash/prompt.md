In `lib/game/entity/complex_entity.dart`, `lib/game/ai/ai.dart`, and `lib/game/ai/behaviors/behavior_context.dart`, accessing `entity.ai` on an unmounted `ComplexEntity` currently crashes with an unhandled assertion:
`'package:flame/src/components/mixins/has_game_reference.dart': Failed assertion: 'game != null': Could not find Game instance: the component is detached from the component tree`
because `ArtificialIntelligence` eagerly requires a `GiantRobotGame` reference in its constructor before the entity is mounted into the game tree.

Update the AI component and entity initialization to be lazy:
1. `ArtificialIntelligence`:
   - Change constructor to take only `(ComplexEntity self)`.
   - Provide a getter `GiantRobotGame get gameRef => self.game;` that resolves the game reference lazily.
2. `BehaviorContext`:
   - Accept an optional `GiantRobotGame? game` override in constructor (`BehaviorContext(this.entity, [GiantRobotGame? game])`).
   - Resolve `_game` lazily via `_gameOverride ?? entity.game`.
   - Lazily initialize `actuationStateContext = ActuationStateContext(_game)`.
3. `ComplexEntity`:
   - Construct `ai` using `ArtificialIntelligence(this)`.
   - In `onChildrenChanged()`, ensure `isMounted && game.isPlayer(this)` is checked before calling `game.onPlayerChildrenChanged()`.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
