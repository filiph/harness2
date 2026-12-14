# Tool Guidance

- **Prefer structured tools**: Prefer dedicated file inspection and editing tools (`read`, `glob`, `grep`, `edit`) over ad-hoc shell commands (`cat`, `sed`, `awk`, `find`).
- **Never pipe searches through truncation**: Avoid piping analyzer, compiler, or test outputs through `head`, `tail`, or custom filters that hide critical diagnostics or error messages.
- **Systematic diagnosis on errors**: When a tool fails (command not found, syntax error, missing dependencies, timeout), classify the root cause before attempting a fix. Never repeatedly execute the same failing command.
