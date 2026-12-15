---
name: filiph-sortdart
description: Check or apply member ordering in Dart files using sortdart (constructors top, public before private, statics first).
---

# Dart Member Ordering with sortdart

Use this skill when introducing new classes, adding methods, or ordering members in Dart files to ensure consistent, idiomatic member ordering:
- Static members and constants first
- Constructors (including named and factory constructors) at the top
- Public fields and getters/setters before private fields
- Public methods before private helper methods (`_helper()`)

## 1. Automated Sorting Helper

Run the sorting helper located in this skill:

```sh
# Check if file is sorted
python3 scripts/dart_sort.py --check path/to/file.dart

# Sort and overwrite in-place
python3 scripts/dart_sort.py --overwrite path/to/file.dart
```

*(Direct fallback: `sortdart --sort-constructors-first --check <file>` or `dart pub global activate sort_dart_members`)*

## 2. Safe Application Strategy
- **New Dart Files**: For newly created files, run `python3 scripts/dart_sort.py --overwrite <file>` to format all members cleanly.
- **Existing Dart Files**:
  - Check first with `python3 scripts/dart_sort.py --check <file>`.
  - If `--check` passes: you can safely run `--overwrite` after adding your members.
  - If `--check` fails on the baseline file: **DO NOT** run `--overwrite` across the entire legacy file, as it will create huge noisy diffs that touch unrelated code. Instead, manually place your new members in their natural idiomatic positions (constructors at the top, public methods before private helpers).
