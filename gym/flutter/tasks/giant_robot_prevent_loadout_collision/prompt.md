In `lib/run/run_state.dart`, inside `_updatePlayerLoadout()`, multiple tech perks conflict when installed because they assign subsystems to the same hardpoints:
- `Tech.turretDeployer` and `Tech.mineLayer` both install to `lowerCentralTorsoHardpoint.id.value`, stomping each other.
- `Tech.deepfake` currently uses `upperCentralTorsoHardpoint.id.value`.

Update `_updatePlayerLoadout()` in `lib/run/run_state.dart`:
1. Assign `Tech.deepfake` to `upperRightTorsoHardpoint.id.value`.
2. Assign `Tech.turretDeployer` to `upperCentralTorsoHardpoint.id.value`.
3. Keep `Tech.mineLayer` on `lowerCentralTorsoHardpoint.id.value`.
4. Keep `Tech.predictiveTracking` on `rightTorsoHardpoint.id.value`.
5. Add an assertion in each block ensuring that the targeted hardpoint is not already present in `playerLoadout.installed`:
   `assert(!playerLoadout.installed.containsKey(...), 'Something is already installed on that hardpoint');`

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
