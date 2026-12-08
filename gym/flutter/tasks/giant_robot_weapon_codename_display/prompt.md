In `lib/game/ui/player_info/weapons_info_table.dart`, inside `_SingleWeaponRow.build`, the weapon name is currently displayed solely using `weapon.part.partName.toUpperCase()`.

Update `_SingleWeaponRow.build`:
1. Compute the weapon display name:
   - If `weapon.part.subsystemDefinition` is non-null, format the name as `${subsystemDefinition.codename.toUpperCase()} ${subsystemDefinition.versionLabel.toUpperCase()}` (e.g., `'GATLING D1'`).
   - Otherwise, fall back to `weapon.part.partName.toUpperCase()`.
2. Use this computed `name` in both the `HelpContents(title: name.toUpperCase(), ...)` tooltip and the `Text(name.toUpperCase(), ...)` label in the row.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
