---
name: filiph-dart-cleanup
description: Clean up and format Dart code after you're done with a task. Do this before presenting your code to the user.
---

## Ordering

The user prefers automatically ordered files using the `sortdart` tool.

First, check that the tool is installed with `sortdart --help`,
and if it's not, run `dart pub global activate sort_dart_members`.

Second, you can check if a file is already sorted:

```sh
sortdart path/to/file.dart --check
```

This only outputs whether or not that file is already sorted,
and also expresses the same result with an exit code (0 = sorted, 1 = not).

Third, if you want to see what a file will look like:

```sh
sortdart path/to/file.dart
```

This will output the sorted file to stdout.
Avoid this unless you're really curious and can't risk using the in-place method below, or if you come up with some fancy unix pipe.

Fourth, if you want to apply the sorting in place, use `--overwrite`:

```sh
sortdart --overwrite path/to/file.dart
```

This rewrites the file. Only do this on your own new Dart files.

### Ordering existing files

If you made changes to an _existing_ Dart file, first try to check if it's already ordered with `--check`. If so, add your stuff wherever you want and then run `sortdart --overwrite`.

But it's very much possible that the existing file is _not_ sorted. There might be good reasons for it, or ordering simply hasn't been a focus.

In that case, DO NOT blindly sort the file. It might discard some important manual sequence, and it will inevitably produce diffs that are irrelevant to your change. Simply try to match the ordering when adding new members.


## Formatting

When ordering is done, run the Dart formatter:

```shell
dart format .
```

The program will output files that have been changed by the formatter.
If any of those is a generated file (e.g. `some.g.dart`)
then you might need to re-run the generator. It's either a `Makefile`
invocation (something like `make generate`) or the usual `build_runner`
invocation (e.g., `flutter pub run build_runner build`).
It'll probably be mentioned in the `README.md` or in `CONTEXT.md`.


## Version control

Unless specifically asked, do NOT commit your changes.
Leave them be so that the user can inspect them.
