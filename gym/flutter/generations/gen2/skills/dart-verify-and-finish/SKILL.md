---
name: dart-verify-and-finish
description: Run single-pass full-package Dart/Flutter static analysis, execute or add targeted tests, preview formatting diffs, and inspect the complete git diff before finishing. Load after completing code edits and before reporting completion.
---

# Dart/Flutter Verify and Finish

Follow this sequence after completing code edits so static analysis, test execution, and diff review finish cleanly without missed regressions or unread edits.

## 1. Run single-pass verification, format check, and test discovery

Run the harness helper script using its exact listed path:

```sh
python3 <harness>/scripts/dart_verify.py
```

This runs full-package `dart analyze` once (printing all errors, warnings, and changed-file diagnostics untruncated while grouping unchanged-file `info`s by rule), checks changed-file formatting non-mutatingly, prints `git status` and `git diff --stat`, flags newly added `print`/`debugPrint` calls, and lists Direct and Related `*_test.dart` matches with the appropriate test runner command.

- Fix every `error`, every `warning`, and any diagnostic of any severity in modified or added files.
- Leave pre-existing `info` diagnostics in untouched files alone. Do not `git stash` to re-run `dart analyze` on `HEAD`.
- **Bounded fallbacks**:
  - Exit code `2` with missing `.dart_tool/package_config.json`: run `flutter pub get` (or `dart pub get`, with `fvm` if `.fvmrc`/`.fvm/` is present) once, then re-run `dart_verify.py`.
  - Timeout on a very large repo: run `python3 <harness>/scripts/dart_verify.py --targets-only` once to verify changed files and report the full-repo timeout honestly. Stop rather than repeating the timed-out command.

## 2. Run targeted tests and verify behavioral/UI coverage

Run matching tests using `python3 <harness>/scripts/dart_test.py <files>` (at its listed path; auto-selects `flutter test` vs `dart test` and `fvm` if `.fvmrc`/`.fvm/` exists, preserves exit codes, and compacts `leak_tracker`/duplicate framework dumps without `/tmp` redirects or `head`/`tail`):

- Run all **Direct matches** reported by `dart_verify.py`, plus feature-relevant **Related caller/feature tests** (avoid blindly running unrelated broad widget/integration suites).
- Whenever adding new tests or updating tests for behavioral, assertion, or UI changes (and whenever a behavioral change lacks direct test coverage in a repository with a `test/` suite, unless test edits are out of scope), load the `flutter-dart-testing` skill to ensure nominal/fallback, exact boundary, clamping/edge, combined-interaction, and coupled UI coverage.
- Classify any test failure strictly from local workspace code and the user request—never inspect outside the workspace or query the web:
  - **Bug in your edit**: fix it and re-run.
  - **Existing test asserting superseded pre-change behavior**: update the expectation to the new contract without deleting or weakening coverage.
  - **Requested assertion contradicts valid default state**: load `dart-state-invariants`—never ship a guaranteed `AssertionError` on valid default state; guard the true invariant, confirm tests pass, and report the conflict with file-and-line evidence.
  - **Unrelated pre-existing failure**: verify once on untouched code if needed (in `zsh`, avoid `status=...`; use `rc=$?`) and report clearly instead of looping.

## 3. Inspect the complete diff and scoped formatting

Run `git status --short` and `git diff` and read every changed hunk (plus any untracked new files listed by `git status --short`) in full (do not rely on `edit` confirmations or truncated `read` slices):

- Confirm every edit site matches the request, only intended files were modified, and no debug prints, temporary files, or unrelated edits remain.
- Never run repo-wide `dart format .` or sort unrelated members in existing files. If `dart_verify.py` reports a formatting diff on an edited file, preview `dart format --output=show <file> | diff -u <file> -` first so formatting stays scoped to your edits.
- If you made any edit during verification or added tests, re-run `dart_verify.py` and the affected test file(s) once after the final edit.

## 4. Report accurately

State only what you actually ran and observed: exact analysis scope (`full_package` vs `targets_only`), exact error/warning/changed-file counts, grouped pre-existing `info` summary if present, exact test files executed and their outcomes, and any prompt-vs-codebase discrepancy or pre-existing failure observed.
