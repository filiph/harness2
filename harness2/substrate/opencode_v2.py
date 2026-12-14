# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""OpencodeV2Substrate: the local OpenCode V2 binary (`opencode`, config.OPENCODE_BIN) as a
solver substrate and improver channel, isolated per run through XDG directories.

Carries the c1..c7 surface (OPENCODE_V2_SURFACE; V2 TypeScript plugins are deferred, so
`plugin_dir=None`), renders an editable tree into a substrate-native bundle
(INSTRUCTIONS.md + skills/ + agents/ + scripts/) without touching the target repo, writes
the per-rollout `opencode.jsonc` permission fence, and parses the V2 `--format json` JSONL
event stream into the shared trajectory grammar plus token/cost telemetry.

The V1 OpenCode implementation (substrate/opencode.py) is untouched.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .. import config
from ..core import runmark as RM
from ..core import tree as HT
from ..core.tree import SurfaceSpec
from .base import Install, Launcher, RunRequest

OPENCODE_V2_SURFACE = SurfaceSpec(
    name="opencode_v2",
    always_on=(
        "systemprompt.md",
        "guardrails.md",
        "LongTermMEMORY.md",
        "tool_descriptions/tool_guidance.md",
    ),
    always_on_max=24_000,
    always_on_cap_reason="every token here competes with the agent's own output budget",
    skill_dir="skills",
    skill_name_rule="must_match",
    trigger_hint=(
        "Fix it by adding a trigger line naming `{name}` to systemprompt.md or "
        'guardrails.md, e.g. "When <the situation this skill handles>, load the '
        '`{name}` skill."'
    ),
    autotrigger_file="guardrails.md",
    trigger_line="- When {desc}, load the `{name}` skill.\n",
    subagent_requires_mode=True,
    plugin_dir=None,  # V2 TypeScript plugin/ editing is deferred; tree.py rejects plugin/*
    hooks_file=None,
    stubs=(
        (
            "scripts/README.md",
            "<!-- c7: deterministic Python helpers, run as `python3 scripts/<name>.py`. "
            "Add one by emitting scripts/<name>.py. -->\n",
        ),
        (
            "sub_agents/README.md",
            "<!-- c5: delegated subagents via the `subagent` tool, each spawned in its OWN "
            "context. Add one as sub_agents/<name>/AGENT.md with frontmatter "
            "`mode: subagent` and `description:`. -->\n",
        ),
        (
            "skills/README.md",
            "<!-- c6: reusable workflows loaded on demand via the `skill` tool. Add one as "
            "skills/<name>/SKILL.md with frontmatter `name:` matching the directory and a "
            "`description:`. -->\n",
        ),
    ),
    require_skill_triggers=False,
)


XDG_INSTALL_MODE = "xdg_config_v2"

# Section headers the rendered INSTRUCTIONS.md puts above each always-on file.
_ALWAYS_ON_HEADERS = {
    "systemprompt.md": "# System Prompt",
    "guardrails.md": "# Operating Guardrails",
    "LongTermMEMORY.md": "# Long-Term Memory",
    "tool_descriptions/tool_guidance.md": "# Tool Guidance",
}

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)

# OpenCode V2's built-in agent tool surface. Telemetry counts invocations of these tools;
# ambient tools of the surrounding harness (e.g. Code Mode's `execute`) still render into
# the trajectory but are not agent tool calls.
_V2_TOOLS = frozenset(
    {
        "shell",
        "bash",
        "read",
        "edit",
        "write",
        "patch",
        "multiedit",
        "glob",
        "grep",
        "ls",
        "list",
        "skill",
        "subagent",
        "task",
        "todowrite",
        "todoread",
        "webfetch",
        "websearch",
        "question",
        "apply_patch",
    }
)

_TRUNC_FMT = "…(+{n} chars — render truncation)"


def _clip(s: Any, n: int) -> str:
    s = "" if s is None else str(s)
    s = s.replace("\x00", "")
    if n <= 0 or len(s) <= n:
        return s
    return s[:n] + _TRUNC_FMT.format(n=len(s) - n)


def _cfg(runtime_cfg: Any, name: str, default: Any) -> Any:
    """Read `name` from a runtime config that is either a Mapping or an object."""
    if isinstance(runtime_cfg, Mapping):
        return runtime_cfg.get(name, default)
    return getattr(runtime_cfg, name, default)


@dataclass(frozen=True)
class RenderManifest:
    """Where a rendered OpenCode V2 bundle lives, and what it contains."""

    instructions_path: Path
    skills_dir: Path
    agents_dir: Path
    scripts_dir: Path
    skill_names: tuple[str, ...]
    subagent_names: tuple[str, ...]
    script_names: tuple[str, ...]


def _strip_comments(text: str) -> str:
    return _HTML_COMMENT.sub("", text)


def _ensure_subagent_mode(text: str) -> str:
    """Guarantee `mode: subagent` frontmatter on a rendered agent file."""
    if re.search(r"^mode:\s*subagent\s*$", text[:600], re.M):
        return text
    if text.startswith("---\n") or text.startswith("---\r\n"):
        return "---\nmode: subagent\n" + text[4:]
    return "---\nmode: subagent\n---\n\n" + text


def render_opencode_v2_tree(
    staged_tree: Path,
    render_dir: Path,
    *,
    script_root: Path | None = None,
    header: str = "",
) -> RenderManifest:
    """Render an editable c1..c7 tree into an OpenCode V2 bundle under `render_dir`.

    Never touches the target workspace: everything lands in `render_dir`.

    - `INSTRUCTIONS.md`: the non-empty, comment-stripped always-on files under section
      headers, plus a `# Helper Scripts` listing that points at
      `<script_root or render_dir>/scripts/<name>.py` (absolute paths resolve from any repo
      cwd without writing into `<repo>/scripts/`).
    - `skills/<name>/` copied intact (SKILL.md plus sibling `scripts/` / `references/`).
    - `sub_agents/<name>/AGENT.md` -> `agents/<name>.md` with `mode: subagent` frontmatter.
    - `scripts/<name>.py` (non-`_` helpers) -> `scripts/`.
    """
    staged_tree = Path(staged_tree)
    render_dir = Path(render_dir)
    skills_dir = render_dir / "skills"
    agents_dir = render_dir / "agents"
    scripts_dir = render_dir / "scripts"
    for d in (render_dir, skills_dir, agents_dir, scripts_dir):
        d.mkdir(parents=True, exist_ok=True)

    skill_names: list[str] = []
    for skill_md in sorted(staged_tree.glob("skills/*/SKILL.md")):
        name = skill_md.parent.name
        shutil.copytree(skill_md.parent, skills_dir / name, dirs_exist_ok=True)
        skill_names.append(name)

    subagent_names: list[str] = []
    for agent_md in sorted(staged_tree.glob("sub_agents/*/AGENT.md")):
        name = agent_md.parent.name
        agents_dir.mkdir(parents=True, exist_ok=True)
        (agents_dir / f"{name}.md").write_text(
            _ensure_subagent_mode(agent_md.read_text(encoding="utf-8", errors="replace")),
            encoding="utf-8",
        )
        subagent_names.append(name)

    script_names: list[str] = []
    for script in sorted(staged_tree.glob("scripts/*.py")):
        if script.name.startswith("_"):
            continue
        shutil.copyfile(script, scripts_dir / script.name)
        script_names.append(script.name)

    sections: list[str] = []
    if header.strip():
        sections.append(header.strip())
    for rel in OPENCODE_V2_SURFACE.always_on:
        p = staged_tree / rel
        if not p.is_file():
            continue
        body = _strip_comments(p.read_text(encoding="utf-8", errors="replace")).strip()
        if not body:
            continue
        sections.append(f"{_ALWAYS_ON_HEADERS.get(rel, '# ' + rel)}\n\n{body}")
    if script_names:
        root = Path(script_root) if script_root is not None else render_dir
        listing = "\n".join(
            f"- `{root / 'scripts' / name}` — run as `python3 {root / 'scripts' / name}`"
            for name in script_names
        )
        sections.append(f"# Helper Scripts\n\n{listing}")
    instructions_path = render_dir / "INSTRUCTIONS.md"
    instructions_path.write_text("\n\n---\n\n".join(sections) + "\n", encoding="utf-8")

    return RenderManifest(
        instructions_path=instructions_path,
        skills_dir=skills_dir,
        agents_dir=agents_dir,
        scripts_dir=scripts_dir,
        skill_names=tuple(sorted(skill_names)),
        subagent_names=tuple(sorted(subagent_names)),
        script_names=tuple(sorted(script_names)),
    )


def _sdk_root() -> Path | None:
    """The Flutter/Dart SDK root behind the `flutter`/`dart` binary on PATH, if any."""
    binary = shutil.which("flutter") or shutil.which("dart")
    if not binary:
        return None
    p = Path(binary).resolve()
    return p.parent.parent if p.parent.name == "bin" else p.parent


def write_rollout_config(
    xdg_cfg_dir: Path,
    manifest: RenderManifest,
    *,
    runtime_cfg: Any,
    workspace: Path,
    render_dir: Path,
) -> Path:
    """Write `<xdg_cfg_dir>/opencode/opencode.jsonc` fencing one isolated rollout.

    Permissions are ordered and last-match-wins: ambient skills are hidden (deny `*` then
    allow exactly the manifest's skills), everything outside the render dir / /tmp / SDK /
    pub-cache / extra read roots is denied as `external_directory` (paths inside `workspace`
    are internal), read-only external roots deny `edit`, and every
    `runtime_cfg.deny_shell_patterns` entry denies its `shell` pattern.
    """
    xdg_cfg_dir = Path(xdg_cfg_dir)
    workspace = Path(workspace)
    render_dir = Path(render_dir)
    oc_dir = xdg_cfg_dir / "opencode"
    oc_dir.mkdir(parents=True, exist_ok=True)

    cfg: dict[str, Any] = {
        "$schema": "https://opencode.ai/config.json",
        "instructions": [str(manifest.instructions_path)],
        "skills": [str(manifest.skills_dir)],
        "agents": {"build": {"steps": int(_cfg(runtime_cfg, "solver_steps", 120))}},
        "snapshots": False,
    }

    mcp = _cfg(runtime_cfg, "mcp", {})
    servers = mcp.get("servers", {}) if isinstance(mcp, Mapping) else {}
    if not servers:
        servers = _cfg(runtime_cfg, "mcp_servers", {})
    enabled = {
        name: {k: v for k, v in srv.items() if k != "enabled"}
        for name, srv in servers.items()
        if isinstance(srv, Mapping) and srv.get("enabled", True)
    }
    if enabled:
        cfg["mcp"] = {"servers": enabled}

    permissions: list[dict[str, str]] = [
        # Ambient skill isolation without faking $HOME (keeps ~/.pub-cache and the SDK).
        {"action": "skill", "resource": "*", "effect": "deny"},
    ]
    for name in manifest.skill_names:
        permissions.append({"action": "skill", "resource": name, "effect": "allow"})

    sdk_root = _sdk_root()
    pub_cache = Path.home() / ".pub-cache"
    extra_roots = [Path(r) for r in (_cfg(runtime_cfg, "extra_read_roots", []) or [])]
    read_roots = [
        render_dir,
        Path("/tmp"),
        pub_cache,
        *([sdk_root] if sdk_root else []),
        *extra_roots,
    ]

    permissions.append({"action": "external_directory", "resource": "*", "effect": "deny"})
    for root in read_roots:
        permissions.append(
            {"action": "external_directory", "resource": f"{root}/*", "effect": "allow"}
        )
    # The workspace itself is internal, not external; make the edit fence explicit anyway.
    permissions.append(
        {"action": "external_directory", "resource": f"{workspace}/*", "effect": "allow"}
    )
    permissions.append({"action": "edit", "resource": f"{workspace}/**", "effect": "allow"})

    read_only_roots = [render_dir, pub_cache, *([sdk_root] if sdk_root else []), *extra_roots]
    for root in read_only_roots:
        permissions.append({"action": "edit", "resource": f"{root}/*", "effect": "deny"})

    for pattern in _cfg(runtime_cfg, "deny_shell_patterns", []) or []:
        permissions.append({"action": "shell", "resource": str(pattern), "effect": "deny"})

    cfg["permissions"] = permissions

    out = oc_dir / "opencode.jsonc"
    body = json.dumps(cfg, indent=2, ensure_ascii=False)
    out.write_text(
        "// Written by harness2 for one isolated OpenCode V2 rollout; do not edit.\n" + body + "\n",
        encoding="utf-8",
    )
    return out


@dataclass(frozen=True)
class ParsedStream:
    """A parsed V2 event stream: the shared-grammar trajectory plus telemetry."""

    trajectory: str
    telemetry: dict


def _iter_events(path: Path):
    """Yield every parseable JSON object of a JSONL event stream, skipping junk lines."""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for ln in raw.splitlines():
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            ev = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict):
            yield ev


def _event_message(err: Any) -> str:
    if isinstance(err, dict):
        data = err.get("data")
        msg = (data or {}).get("message") if isinstance(data, dict) else None
        return str(msg or err.get("message") or err.get("name") or json.dumps(err)[:300])
    return str(err or "")


def _render_args(tin: Any, args_cap: int) -> str:
    """`shell({"command": "git status"})` renders as `shell("git status")` when the input is
    a single string field; anything else renders as JSON."""
    if isinstance(tin, dict) and len(tin) == 1:
        (value,) = tin.values()
        if isinstance(value, str):
            return _clip(json.dumps(value, ensure_ascii=False), args_cap)
    if tin is None:
        return ""
    return _clip(json.dumps(tin, default=str, ensure_ascii=False), args_cap)


def parse_v2_events(
    path: Path, *, obs_trunc: int, max_chars: int, args_trunc: int = 400
) -> ParsedStream:
    """Parse an OpenCode V2 `--format json` JSONL stream into (trajectory, telemetry).

    The trajectory uses the shared grammar: `[ASSISTANT]`, `[THINKING]`,
    `[ACTION] <tool>(<args>)`, `[OBSERVATION]`, `[OBSERVATION ERROR]`, `[ERROR]`.
    Telemetry carries tokens (input/output/reasoning/cache_read/cache_write/total), cost_usd
    (summed over `step-finish`/`step_finish` parts), steps, tool_calls, tool_errors and
    errors. Parsing is defensive: the V2 schema is locked to
    tests/fixtures/opencode_v2_events.jsonl (Gate 0).
    """
    text_tags = {"text": "ASSISTANT", "reasoning": "THINKING"}
    args_cap = int(args_trunc)
    tokens = {
        "input": 0,
        "output": 0,
        "reasoning": 0,
        "cache_read": 0,
        "cache_write": 0,
        "total": 0,
    }
    telemetry: dict[str, Any] = {
        "tokens": tokens,
        "cost_usd": 0.0,
        "steps": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "errors": [],
    }
    lines: list[str] = []
    try:
        Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return ParsedStream(f"(failed to read trajectory: {e})", telemetry)

    for ev in _iter_events(path):
        part = ev.get("part") if isinstance(ev.get("part"), dict) else ev
        ptype = part.get("type") or ev.get("type")
        if ptype == "error" or (ev.get("type") == "error" and "part" not in ev):
            msg = _clip(_event_message(ev.get("error")), 300)
            if msg.strip():
                telemetry["errors"].append(msg)
                lines.append(f"[ERROR] {msg}")
            continue
        if ptype in text_tags:
            txt = part.get("text") or part.get("content")
            if isinstance(txt, str) and txt.strip():
                lines.append(f"[{text_tags[ptype]}] {_clip(txt, obs_trunc)}")
        elif ptype in ("tool", "tool_use", "tool_call", "tool-invocation"):
            name = (
                part.get("tool")
                or ev.get("tool")
                or part.get("name")
                or (part.get("toolInvocation") or {}).get("toolName")
                or "tool"
            )
            state = part.get("state") if isinstance(part.get("state"), dict) else part
            status = state.get("status", "")
            tin = state.get("input", part.get("input", part.get("args")))
            tout = state.get("output", state.get("result", part.get("output")))
            lines.append(f"[ACTION] {name}({_render_args(tin, args_cap)})")
            if name in _V2_TOOLS:
                telemetry["tool_calls"] += 1
                if status == "error":
                    telemetry["tool_errors"] += 1
            if status == "error":
                lines.append(f"[OBSERVATION ERROR] {_clip(state.get('error'), obs_trunc)}")
            elif tout is not None:
                lines.append(f"[OBSERVATION] {_clip(tout, obs_trunc)}")
        elif ptype in ("step-finish", "step_finish"):
            telemetry["steps"] += 1
            cost = part.get("cost", ev.get("cost"))
            if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                telemetry["cost_usd"] += float(cost)
            t = part.get("tokens") if isinstance(part.get("tokens"), dict) else ev.get("tokens")
            if isinstance(t, dict):
                for key in ("input", "output", "reasoning"):
                    v = t.get(key)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        tokens[key] += int(v)
                cache = t.get("cache") if isinstance(t.get("cache"), dict) else {}
                for key, src in (("cache_read", "read"), ("cache_write", "write")):
                    v = cache.get(src, t.get(key))
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        tokens[key] += int(v)

    tokens["total"] = (
        tokens["input"]
        + tokens["output"]
        + tokens["reasoning"]
        + tokens["cache_read"]
        + tokens["cache_write"]
    )
    telemetry["cost_usd"] = round(float(telemetry["cost_usd"]), 6)

    rendered = "\n".join(lines).strip()
    if not rendered:
        rendered = "(no parseable events in trajectory)"
    if len(rendered) > max_chars:
        dropped = len(rendered) - max_chars
        rendered = rendered[:max_chars] + "\n" + _TRUNC_FMT.format(n=dropped)
    return ParsedStream(rendered, telemetry)


def assistant_text(path: Path) -> str:
    """The concatenated assistant `text` parts of a V2 event stream (the reply fallback)."""
    texts: list[str] = []
    for ev in _iter_events(path):
        part = ev.get("part") if isinstance(ev.get("part"), dict) else ev
        if (part.get("type") or ev.get("type")) == "text":
            t = part.get("text")
            if isinstance(t, str) and t.strip():
                texts.append(t)
    return "\n\n".join(texts)


def openrouter_key_from_db(db_path: Path | None = None) -> str:
    """Best-effort OpenRouter key lookup in the local OpenCode V2 auth database.

    Returns the first `sk-or-…` value found in any table, or "" when the db is missing or
    unreadable. Used as the auth fallback when `OPENROUTER_API_KEY` is not in the env.
    """
    if db_path is None:
        db_path = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
    db_path = Path(db_path)
    if not db_path.is_file():
        return ""
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return ""
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            try:
                rows = con.execute(f'SELECT * FROM "{table}"').fetchall()
            except sqlite3.Error:
                continue
            for row in rows:
                for value in row:
                    if isinstance(value, str):
                        if value.startswith("sk-or-"):
                            return value
                        if "sk-or-" in value:
                            try:
                                d = json.loads(value)
                                k = d.get("key") or ""
                                if isinstance(k, str) and k.startswith("sk-or-"):
                                    return k
                            except Exception:
                                pass
    except sqlite3.Error:
        return ""
    finally:
        con.close()
    return ""


class OpencodeV2Substrate:
    """The local OpenCode V2 binary behind the one Substrate interface."""

    name = "oc2"

    def __init__(self, launcher: Launcher | None = None):
        self._launcher = launcher

    def surface(self) -> SurfaceSpec:
        return OPENCODE_V2_SURFACE

    def materialise(self, tree_dir: Path, spec, ctx: Mapping[str, str]) -> Install:
        mode = getattr(spec, "install_mode", "")
        if mode != XDG_INSTALL_MODE:
            raise ValueError(
                f"install_mode {mode!r} is not an opencode_v2 mode; this substrate supports "
                f"{(XDG_INSTALL_MODE,)} (the V1 modes belong to OpencodeSubstrate)"
            )
        tree_dir = Path(tree_dir)
        if not HT.is_tree(OPENCODE_V2_SURFACE, tree_dir):
            raise ValueError(
                f"{tree_dir} is not an opencode_v2 harness tree (no always-on file present)"
            )
        staged = Path(tempfile.mkdtemp(prefix="adapt-oc2-"))
        try:
            shutil.copytree(tree_dir, staged, dirs_exist_ok=True)
            for key, body in ctx.items():
                if key.startswith("file:"):
                    rel = HT.normalize_rel(key[len("file:") :])
                    p = staged / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(body, encoding="utf-8")
            render_dir = staged / "render"
            manifest = render_opencode_v2_tree(staged, render_dir)
        except BaseException:
            shutil.rmtree(staged, ignore_errors=True)
            raise
        return Install(
            staging_dir=staged,
            fingerprint=RM.fingerprint(tree_dir),
            extras={
                "install_mode": mode,
                "render_dir": str(render_dir),
                "instructions_path": str(manifest.instructions_path),
                "skills_dir": str(manifest.skills_dir),
                "agents_dir": str(manifest.agents_dir),
                "scripts_dir": str(manifest.scripts_dir),
            },
        )

    def execute(
        self, task_ref: str, install: Install, run_ids: list[str], timeout: int
    ) -> list[Path]:
        if self._launcher is None:
            raise RuntimeError(
                "OpencodeV2Substrate was constructed without a launcher body; the benchmark "
                "adapter must supply one (it owns runner choice, env wiring and read-back "
                "locations)"
            )
        return self._launcher(
            RunRequest(task_ref=task_ref, run_ids=tuple(run_ids), timeout=int(timeout)), install
        )

    def read_trajectory(
        self, stream_path: Path, *, obs_trunc: int, max_chars: int, args_trunc: int = 400
    ) -> str:
        return parse_v2_events(
            Path(stream_path), obs_trunc=obs_trunc, max_chars=max_chars, args_trunc=args_trunc
        ).trajectory

    def preflight(self) -> None:
        """Check the OpenCode V2 binary is reachable; starts nothing."""
        binary = config.OPENCODE_BIN
        if Path(binary).is_file() or shutil.which(binary):
            return
        raise RuntimeError(
            f"OpenCode V2 binary {binary!r} not found on PATH: install opencode (v2) or set "
            "HARNESS2_OPENCODE_BIN to its absolute path."
        )


__all__ = [
    "OPENCODE_V2_SURFACE",
    "XDG_INSTALL_MODE",
    "RenderManifest",
    "ParsedStream",
    "OpencodeV2Substrate",
    "render_opencode_v2_tree",
    "write_rollout_config",
    "parse_v2_events",
    "assistant_text",
    "openrouter_key_from_db",
]
