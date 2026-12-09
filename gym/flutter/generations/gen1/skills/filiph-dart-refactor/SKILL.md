---
name: filiph-dart-refactor
description: Use for Dart/Flutter refactorings (rename, extract method/widget, move code to another file) and code insight (find references, symbol info such as where is it defined, documentation). Uses the Dart Analysis Server via LSP, with regex fallbacks. STRONGLY PREFER using this over custom python scripts.
---

# filiph-dart-refactor

Standalone CLI that talks to the Dart Analysis Server over LSP (stdio, JSON-RPC)
to perform precise semantic refactorings, with regex fallbacks for rename/references.
Pure Python standard library — no pip dependencies.

## Invocation

Always run through `uv` (PEP 723 inline metadata), from anywhere:

```sh
uv run skills/filiph-dart-refactor/scripts/dart_refactor.py <subcommand> [args]
```

The script prefers `fvm dart` and falls back to `dart`, locates the project root
by walking up to `pubspec.yaml`, and prints pretty-printed JSON with
**1-based** line and column numbers on stdout. Exit code 0 on success.

Positions accept a shorthand or explicit flags:

- Point: `lib/main.dart:10:5` or `--file lib/main.dart --line 10 --col 5`
- Range: `lib/main.dart:10:5-14:1` or `--file ... --start-line 10 --start-col 5 --end-line 14 --end-col 1`

## Subcommands

### `rename` — rename a symbol project-wide

```sh
# LSP semantic rename (renames symbol at given position in-place; add --dry-run to preview)
uv run .../dart_refactor.py rename lib/main.dart:10:5 --new-name newName
uv run .../dart_refactor.py rename --file lib/main.dart --line 10 --col 5 --new-name newName --dry-run

# Regex fallback (word-boundary replace across *.dart under --path, default cwd)
uv run .../dart_refactor.py rename --old-name oldName --new-name newName [--path lib] [--dry-run]
```

### `references` — find all references to a symbol

```sh
# Returns references to the symbol at given position.
uv run .../dart_refactor.py references lib/main.dart:10:5
# Regex fallback:
uv run .../dart_refactor.py references --symbol mySymbol [--path lib]
```

Output: `count` plus a list of `{path, line, col, end_line, end_col, line_text}` (1-based).

### `symbol-info` — type, docs, definition of a symbol

```sh
uv run .../dart_refactor.py symbol-info lib/main.dart:10:5
```

Output includes `type`, markdown `documentation` (hover), and `definition` range (1-based).

### `extract-method` — extract a range into a new method

```sh
uv run .../dart_refactor.py extract-method lib/main.dart:12:3-15:4 --name computeTotal
```

`--name` is required. The generated placeholder (`newMethod`) is automatically
substituted with `--name` before applying. In-place by default; `--dry-run` previews.

### `extract-widget` — extract a widget range into a StatelessWidget

```sh
uv run .../dart_refactor.py extract-widget lib/main.dart:20:5-30:6 --name MyCard
```

Same rules as `extract-method`; placeholder `NewWidget` is substituted with `--name`.

### `extract-to-file` — move lines from one file to another

```sh
uv run .../dart_refactor.py extract-to-file \
  --source lib/a.dart --start-line 10 --end-line 20 --target lib/b.dart [--symbol helper]
```

Moves the 1-based inclusive line range from `--source` to `--target`. The source gets
an `import 'package:<pkg>/...';` (derived from `pubspec.yaml`) or a relative import if
the target is outside `lib/`; all `import ...;` lines from the source are copied to the
top of the target. In-place by default; `--dry-run` previews.

## Notes

- All subcommands mutate files in place unless `--dry-run` is passed.
- The tool never runs `dart format` or `dart fix` — files are left exactly as produced.
- Normal failures print a JSON `{"error": ...}` to stderr and exit non-zero.
