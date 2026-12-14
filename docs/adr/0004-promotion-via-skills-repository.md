# Promotion via Personal Skills Repository (`filiph-skills`)

Instead of writing directly into `~/.config/opencode/flutter-harness` and modifying project-level configuration files, `harness2-promote` publishes verified generations into an isolated subdirectory of the user's personal dotfiles/skills repository (`~/dev/filiph-skills/harness2/`). Deployment to live OpenCode directories is handled manually by the user via `link.sh` after git diff review, with hand-written personal configurations taking precedence over bred assets upon collisions.

## Considered Options

- **Direct Global Installation (`~/.config/opencode/flutter-harness`)**: Overwrites global configuration without human git diff inspection, blends machine-bred code with curated personal configs, and requires custom per-project opt-ins (`.opencode/opencode.jsonc`).
- **Fully Automated Deployment**: Having `harness2-promote` update `~/dev/filiph-skills` and automatically execute `link.sh`. Faster, but bypasses human review before activating changes in live daily coding.
- **Two-Stage Promotion via `filiph-skills` with Hand-Written Precedence**:
  1. `harness2-promote` populates `~/dev/filiph-skills/harness2/` with bred skills, subagents, and rendered Base Harness instructions (`AGENTS.md`), alongside provenance metadata (`README.md`).
  2. Hand-written personal skills, custom commands (`quick.md`, `peer-review.md`), and agents in `~/dev/filiph-skills` remain distinct from machine-bred assets.
  3. The user reviews the git diff inside `~/dev/filiph-skills` and manually runs `./link.sh`.
  4. On collisions (e.g. `reviewer.md`), hand-written definitions win, with a notice emitted to stderr.

## Consequences

- `harness2-promote` has zero side-effects on live `~/.config/opencode/` or `~/.agents/skills/` until the user runs `link.sh`.
- The user's entire OpenCode environment (skills, subagents, commands, `opencode.json`) is centralized in `~/dev/filiph-skills` as a clean, version-controlled repository.
- Distinct separation is maintained between curated hand-written assets (`skills/`, `agents/`, `commands/`) and bred assets (`harness2/skills/`, `harness2/agents/`, `harness2/AGENTS.md`).
- Safety backups are managed by the user using their own standard git or filesystem tools.
