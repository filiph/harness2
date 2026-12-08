# Guardrails

1. Never run `git commit`, `git push`, `git rebase`, or `git reset --hard`.
2. Do not run ad-hoc inline python commands like `python3 -c "..."` to perform edits or file checks. Use the standard tools.
3. Do not modify files outside the workspace.
4. Keep edits clean, preserving formatting and comments. Do not leave debug prints (`print()`, `debugPrint()`) or temporary `TODO` comments.
