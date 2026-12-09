---
name: dart-state-invariants
description: Practitioner checks for reconciling Dart/Flutter state mutations, runtime assert(...) preconditions, immutable copyWith/map updates, slot/type compatibility, and prompt-vs-codebase invariant conflicts before editing.
---

# Dart State Invariants & Conflict Reconciliation

Use this checklist whenever a change modifies state-construction logic, map/slot assignments, immutable `copyWith` flows, or runtime `assert(...)` preconditions, or when the request does not match the repository verbatim.

## 1. Trace Baseline State & Constraints (Analytic Move)
Before editing, trace and compare three inputs from the workspace:
1. **Initial/baseline state**: Inspect the factory/constructor creating the starting state (e.g., default/initial factories, initial field values, default map entries) and every earlier conditional block that mutates or copies the same state before the target lines.
2. **Target slot/key constraints**: Inspect the definition of each target key, enum, or slot descriptor to confirm capability/type compatibility (e.g., slot capability flags, allowed value subtypes, key representation such as extension-type `.value` vs wrapper).
3. **Immutable update contract**: Confirm how the model enforces immutability (`Map.unmodifiable`, `List.unmodifiable`, `copyWith`) and whether coupled derived fields (e.g., derived configs, indices, or resource snapshots) must be recomputed in the same step.

## 2. Classify Every Assertion (Artifact Contract)
Dart `assert(condition, message)` executes in debug mode and under `flutter test`/`dart test` (`--enable-asserts`), and is completely unchecked by `dart analyze`. Before writing an `assert(...)` on a map or slot write, classify the write:
- **Empty-slot insertion**: Neither the default state nor any valid prior branch populates `key`.
  - Valid guard: `assert(!collection.containsKey(key), ...)`
- **Intentional upgrade / default replacement**: The baseline/default state already populates `key` with a default/lower-tier entry that this branch intentionally replaces.
  - `!collection.containsKey(key)` is **provably false** at runtime and will crash debug builds and tests with `AssertionError`.
  - Valid guard: assert the expected occupant type or contract (e.g., `assert(collection[key] is ExpectedBaseType, ...)`), matching sibling upgrade branches in the same method.
- **Pairwise exclusivity check**: Across all branches that can be active simultaneously, verify that no two additive branches target the same key unless one intentionally upgrades the other.

## 3. Resolve Prompt-vs-Codebase Mismatches (Decision Rule)
- **Stale or inexact symbol/method name**:
  - *Trigger*: The request names a method or helper that does not exist in the target file, while the referenced domain constants/branches exist in another method or factory (e.g., `Foo.start`).
  - *Action*: Verify via workspace search that no other definition exists, apply the change to the authoritative location without inventing unrequested wrapper methods, and note the actual symbol name in the final summary.
- **Literal assertion contradicts baseline state & passing tests**:
  - *Trigger*: Applying a requested `assert(...)` verbatim causes valid default state or existing passing tests to throw `AssertionError`.
  - *Evidence*: Record the exact file and line populating the default key and the test verifying that replacement behavior.
  - *Action*: Do not ship a guaranteed runtime crash and do not search outside the workspace for external commits. Guard the actual replacement invariant (Section 2), confirm the test suite passes, and explicitly explain the conflict and resolution in the final response.

## 4. Pre-Edit Consistency Check
Before finalizing state edits, confirm:
- [ ] Every target key/slot satisfies its type/capability constraints in the repository.
- [ ] Every added `assert(...)` holds on all valid single-option and multi-option combinations starting from default state.
- [ ] All coupled derived fields (`copyWith`, caches, action/config snapshots) stay in sync.
- [ ] Relevant existing tests have been executed to verify runtime assertions under `--enable-asserts`.
