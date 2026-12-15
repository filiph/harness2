---
name: dart-state-invariants
description: Defensive class invariants, fail-fast constructor and method preconditions, immutable state updates, and package:logging parity.
---

# Dart Defensive Invariants, State Contracts & Logging Parity

Use this checklist whenever modifying constructors, mutating state, adding or reconciling runtime assertions (`assert(...)`), or introducing new classes/services in codebases using structured logging.

## 1. Defensive Fail-Fast Preconditions
Dart code should fail fast when supplied with invalid arguments or invalid state:
- **Constructor preconditions**:
  - Assert parameter bounds, non-empty collections, and valid ranges directly in the initializer list:
    ```dart
    MyClass({required int count, required String name})
        : assert(count >= 0, 'count must be non-negative: $count'),
          assert(name.isNotEmpty, 'name cannot be empty');
    ```
- **Mutating method entry assertions**:
  - Assert state preconditions at the top of mutating methods before performing side effects:
    ```dart
    void updateItem(Item item) {
      assert(!_isDisposed, 'Cannot update a disposed controller');
      assert(_items.containsKey(item.id), 'Item ${item.id} not found in inventory');
      ...
    }
    ```
- **Strict assertion preservation rule**:
  - Assertions are system contracts. **NEVER** delete, weaken, or comment out an existing assertion to make a failing test pass.
  - An assertion may only be modified when the requirement explicitly deprecates that invariant or when replacing it with a demonstrably tighter, more accurate contract.

## 2. Classify Every Slot & State Mutation
Dart `assert(condition, message)` executes under tests and debug mode, but is completely unchecked by `dart analyze`. Before adding an `assert(...)` on a map or slot write, trace default constructors to classify the write:
- **Empty-slot insertion**: Neither the default state nor any prior branch populates `key`.
  - Valid guard: `assert(!collection.containsKey(key), ...)`
- **Intentional upgrade / default replacement**: Baseline state already populates `key` with a default entry that this branch intentionally replaces.
  - `!collection.containsKey(key)` will fail at runtime with `AssertionError`.
  - Valid guard: assert the expected occupant type or contract (e.g. `assert(!collection.containsKey(key) || isExpectedDefault(collection[key]))` or `assert(collection[key] is ExpectedBaseType)`).
- **Coupled derived fields**: When updating immutable models (`copyWith`), recompute derived caches, action snapshots, and config indices in the same atomic step.

## 3. Idiomatic Logging Parity (`package:logging`)
In repositories that establish diagnostic logging, every newly introduced class, service, or state machine must maintain logging parity with peer classes:
- **Logger declaration**: Declare a top-level or static logger matching peer classes:
  ```dart
  import 'package:logging/logging.dart';

  class MyService {
    static final Logger _log = Logger('MyService');
    ...
  }
  ```
- **Event emission**:
  - Log lifecycle transitions (`_log.info('Initializing MyService...');`).
  - Log significant state mutations (`_log.fine('Transitioning state to $nextState');`).
  - Log recovered errors or warnings (`_log.warning('Failed to load cache, falling back to network', error, stackTrace);`).
- **Convention alignment**: Inspect sibling classes in the same module to match exact logger naming conventions (`_log` vs `_logger`), log level usage (`fine`/`info`/`warning`/`severe`), and message formats.

## 4. Resolve Prompt-vs-Codebase Mismatches
- **Stale or inexact symbol name**: When the prompt references a method or symbol that does not exist in the target file, search the workspace for the authoritative implementation. Apply changes there rather than inventing unrequested wrappers.
- **Literal requested assertion contradicts valid default state**: Never ship an assertion that crashes valid default constructors. Guard the true contract (Section 2), confirm tests pass under `--enable-asserts`, and explain the discrepancy with file-and-line evidence in the final summary.

## 5. Pre-Edit Checklist
Before concluding state and class modifications:
- [ ] Constructor and method entry preconditions enforce fail-fast bounds.
- [ ] No pre-existing assertions were deleted or weakened.
- [ ] Added assertions hold across default state and all valid parameter combinations.
- [ ] If peer classes declare loggers, the new class declares `_log` and emits appropriate events.
- [ ] Relevant tests have been executed with assertions enabled to verify runtime contracts.
