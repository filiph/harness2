In `lib/console/commands/saveslot.dart`, add a `reset` subcommand to `SaveSlotConcreteCommand`:

1. Implement a private `_ResetCommand` class extending `SaveSlotCommand`.
   - `name`: `'reset'`
   - `description`: `'Resets the saveslot.'`
   - `runWithSaveSlot(SaveSlot saveSlot)`: reset the saveslot state using `saveSlot.updateFromOther(SaveSlot())`, and call `write('SaveSlot has been reset.')`.
2. Register `_ResetCommand()` as a subcommand in `SaveSlotConcreteCommand()` constructor (`addSubcommand(_ResetCommand())`).

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
