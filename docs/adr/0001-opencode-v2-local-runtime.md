# Target local OpenCode V2 instead of Harness²'s pinned V1 checkout

The `flutter` gym runs both solver rollouts and improver sessions against the user's installed OpenCode V2 binary (`opencode`, currently v2.4.3) rather than Harness²'s pinned V1 checkout (`dependencies/opencode` at v1.14.18 via `bun`), while leaving the V1 `"opencode"` substrate and `jb`/`lab`/`wb` benchmarks untouched.

## Considered Options

- **Pinned OpenCode V1 (`v1.14.18` via `bun`)**: Matches upstream paper reproducibility, but breaks on OpenCode V2's CLI (`--model provider/model#variant` vs `--variant`, no `--dir`), uses a different built-in system prompt, tool surface (`task`/`Bash` vs `subagent`/`shell`), and incompatible V1 plugin API (`@opencode-ai/plugin` vs `@opencode/plugin`), and lacks late-2026 model catalog support.
- **Local OpenCode V2 (`opencode` binary)**: Matches the exact runtime where the bred **Canonical Harness** will run daily, removes `bun` and source-clone setup for `flutter`, supports native `provider/model#variant` and `--standalone --auto --archived` isolation, and lets us mount the harness via `$XDG_CONFIG_HOME/opencode/` without touching the target Git working tree.

## Consequences

- `OpencodeV2Substrate` and the `"opencode_v2"` proposer channel live beside the V1 OpenCode implementation; existing benchmarks remain untouched.
- Exact OpenCode V2 JSONL event framing and telemetry fields must be verified against the local `opencode` binary before running paid sweeps (Gate 0).
- Rollouts isolate ambient skills (`~/.agents/skills`, `~/.claude/skills`) using OpenCode V2's ordered `skill` permission rules rather than rewriting `$HOME`, preserving Flutter SDK and `~/.pub-cache` paths.
