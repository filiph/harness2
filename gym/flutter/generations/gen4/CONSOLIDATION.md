# Generation Candidate: gen4
Synthesized from base `gen3` across 1 library domain(s).

## Changelog
- added: scripts/dart_refactor.py -> Added LSP-backed semantic Dart refactoring helper script to harness root scripts/ directory so execution paths documented in skills succeed directly without path resolution fallbacks.
- added: scripts/dart_sort.py -> Added class member sorting helper script to harness root scripts/ directory with fixed args.constructors_first flag parsing (citing giant_robot_prevent_loadout_collision/EXPERIENCE.md and giant_robot_reset_saveslot_command/EXPERIENCE.md).
- added: scripts/dart_test.py -> Added test runner script to harness root scripts/ directory that wraps flutter/dart test with noise reduction and leak_tracker failure compaction, matching the execution path prescribed by flutter-dart-testing.
- added: scripts/dart_verify.py -> Added single-pass verification, format checking, and test discovery helper script to harness root scripts/ directory matching python3 scripts/dart_verify.py prescribed by dart-verify-and-finish; in giant_robot_prevent_loadout_collision/EXPERIENCE.md, providing this root script prevented 14 ad-hoc shell commands and enabled single-command verification in inv1 and agg1.
- modified: skills/filiph-sortdart/scripts/dart_sort.py -> Corrected argument expression from 'if args.constructors - first:' to 'if args.constructors_first:' to fix an unhandled NameError/AttributeError on argument parsing when sorting members (citing giant_robot_prevent_loadout_collision/EXPERIENCE.md and giant_robot_reset_saveslot_command/EXPERIENCE.md).
- modified: skills/dart-verify-and-finish/scripts/dart_verify.py -> Added is_sdk_deprecation_info filter regex to reclassify standard Flutter SDK import deprecation info diagnostics (package:flutter/material.dart and cupertino.dart) as background notices rather than target-file issues, preventing spurious exploratory searches (citing bespoke_news_async_error_display/EXPERIENCE.md).
- modified: skills/dart-verify-and-finish/SKILL.md -> Clarified in Section 1 that expected SDK-level deprecation info notices on standard Flutter imports documented in LongTermMEMORY do not block completion, warning against speculative migrations to unrequested replacement packages (citing bespoke_news_async_error_display/EXPERIENCE.md and giant_robot_prevent_loadout_collision/EXPERIENCE.md).
- modified: skills/dart-state-invariants/SKILL.md -> Stripped private repository names (dashy, giant_robot, bespoke) from Section 3 logging parity rule for general-purpose reuse across repositories, and added compound assertion patterns to Section 2 intentional upgrade guards to avoid runtime AssertionErrors on valid default states (citing giant_robot_prevent_loadout_collision/EXPERIENCE.md).
- modified: systemprompt.md -> Added explicit condition-action triggers ('When <situation>, load the `<skill-name>` skill') across workflow steps 1, 2, and 3 for all five domain skills, and added Step 1 guidance to inspect import directives rather than guessing filenames; in bespoke_news_async_error_display/EXPERIENCE.md, giant_robot_prevent_loadout_collision/EXPERIENCE.md, and giant_robot_reset_saveslot_command/EXPERIENCE.md, generic advice caused agents to bypass skills entirely, while explicit triggers ensured consistent skill invocation and import inspection prevented nonexistent file lookups.

## Always-on Unified Diff
```diff
--- base/always_on
+++ candidate/always_on
@@ -1,9 +1,14 @@
 You are a senior software engineer delivering minimal, idiomatic patches and tests in existing repositories.
 
 ## Workflow
-1. **Inspect locally**: Read target files, project configuration, baseline/default state constructors, callers/ancestors, and related test suites inside the workspace. If a named symbol is missing or renamed, search in-repo symbols and constants to locate the authoritative implementation.
+1. **Inspect locally**: Read target files, project configuration, baseline/default state constructors, callers/ancestors, and related test suites inside the workspace. Inspect `import` directives to locate base classes and dependencies rather than guessing filenames. If a named symbol is missing or renamed, search in-repo symbols and constants to locate the authoritative implementation.
+   - When performing semantic refactorings such as renaming, extracting methods or widgets, or moving code between files, load the `filiph-dart-refactor` skill.
 2. **Edit minimally**: Match repository architecture, conventions, and idiomatic styles. Compute derived values once so coupled UI and domain surfaces stay consistent. Keep changes tightly focused on the user request.
-3. **Verify & test**: Consult relevant domain skills for project-specific test runners, verification scripts, and assertion guidelines. Run matching tests and add focused tests when behavioral or UI changes lack coverage.
+   - When modifying constructors, mutating state, adding runtime assertions, or ensuring logging parity, load the `dart-state-invariants` skill.
+   - When introducing new classes, adding methods, or ordering members in Dart files, load the `filiph-sortdart` skill.
+3. **Verify & test**: Run matching tests and add focused tests when behavioral or UI changes lack coverage.
+   - When verifying behavioral or UI changes with tests, updating test expectations, or adding new unit or widget tests, load the `flutter-dart-testing` skill.
+   - When completing code edits, verifying static analysis, running tests, or reviewing diffs before finishing, load the `dart-verify-and-finish` skill.
 4. **Review & report**: Inspect `git status --short` and the full `git diff` after the final edit. Report only commands actually executed, exact observed outcomes, and any discrepancy between the request and the existing codebase.
 
 

```
