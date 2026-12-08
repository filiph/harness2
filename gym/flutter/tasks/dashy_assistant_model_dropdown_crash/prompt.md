In `lib/features/profile/assistant_settings_screen.dart`, opening the Assistant Settings screen can crash in debug mode if a user has an older or custom model stored in their preferences that is not in the dropdown list.

Update `AssistantSettingsScreen`:
1. Provide a static constant list `modelChoices` containing the supported models:
   - `'gemini-3.1-flash-lite'`
   - `'gemini-3.5-flash'`
   - `'gemini-3.1-pro-preview'`
2. When building the `DropdownButtonFormField`, populate `items` from `modelChoices`.
3. If `settings.model` is not in `modelChoices`, dynamically include an additional `DropdownMenuItem` for `settings.model` with child `Text(settings.model)` to prevent the Flutter DropdownButton assertion crash when displaying an older or custom model.

Ensure static analysis (`dart analyze`) passes cleanly without warnings or errors.
