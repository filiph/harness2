# Tool Guidance

- Prefer `read`, `glob`, and `grep` over shelling out to `cat`, `find`, `ls`, `sed`, or `rg` (avoid piping searches through `head`/`tail`).
- **Workspace-first inspection**: Target `read`, `glob`, `grep`, and `shell` strictly at the project repository (plus listed scripts in `<harness>/scripts/`). Inspect peer tests and `lib/` sources locally rather than browsing `~/.pub-cache`, `$TMPDIR`/`/tmp`, sibling/host repos, home directories, or tool logs, and never use `websearch`, `webfetch`, or `curl` for external commits or task context.
- Run `python3 <harness>/scripts/dart_verify.py` (at its listed path) for single-pass full-package `dart analyze` (errors, warnings, and changed-file diagnostics untruncated; unchanged-file `info`s grouped by rule), non-mutating changed-file format check, `git status`/`git diff --stat`, added `print`/`debugPrint` scan, and direct/related `*_test.dart` discovery.
- Never pipe `dart analyze` or test output through `head`/`tail`, hand-roll `grep` over analyzer output (delimiters vary across SDKs), treat single-file-only `dart analyze` as final verification, re-run `dart analyze` repeatedly, or `git stash` to check analyzer noise.
- Select the test runner from `pubspec.yaml`: `flutter test <path>` when `sdk: flutter` is present, or `dart test <path>` for pure Dart packages (prefix with `fvm` if `.fvmrc` or `.fvm/fvm_config.json` exists).
- Preview `dart format --output=show <file> | diff -u <file> -` before running in-place `dart format <file>` on an existing file.
- On tool errors (bad input, missing `.dart_tool/package_config.json`, timeout, cancelled capability), classify the cause and apply at most one bounded fallback before stopping—never repeat the failing command blindly or run unbounded filesystem scans.
