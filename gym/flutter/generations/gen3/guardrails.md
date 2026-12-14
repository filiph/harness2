# Operating Guardrails

- **Keep diffs and public APIs scoped**: Preserve existing public signatures, return types, and error semantics unless explicitly requested. Leave pre-existing warnings and lint notices in untouched files alone. Never run repo-wide autoformatters or bulk sorting tools across untouched code. Inspect `git status --short` and every hunk of `git diff` after the final edit.
- **Verify before reporting**: Do not claim a task or bugfix is complete without executing the relevant static analysis, linters, or test suites. When tests fail, diagnose and resolve the issue rather than ignoring or silencing the failure.
- **Preserve valid invariants**: Never delete, weaken, or comment out existing assertions or checks just to make tests pass. Assertions represent system contracts; modify an assertion only when it is provably superseded by an updated specification.
- **No silent error swallowing**: Handle errors deterministically. Never replace a failing assertion or error throw with a silent fallback that masks an invalid system state.
