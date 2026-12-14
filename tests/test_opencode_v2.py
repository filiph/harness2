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

"""Gate 1 tests for the OpenCode V2 substrate, channel, and event parser (offline, no spend)."""

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness2 import config
from harness2.core import tree as HT
from harness2.core.proposer import Proposer
from harness2.core.spec import (
    CHANNELS,
    INSTALL_MODES,
    BenchPrompts,
    BenchSpec,
    ChannelSpec,
    SubstrateLike,
    resolve_channel_model,
)
from harness2.substrate.opencode_v2 import (
    OPENCODE_V2_SURFACE,
    OpencodeV2Substrate,
    assistant_text,
    openrouter_key_from_db,
    parse_v2_events,
    render_opencode_v2_tree,
    write_rollout_config,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "opencode_v2_events.jsonl"


def _load_jsonc(path: Path) -> dict:
    """Parse a .jsonc file: drop full-line `//` comments, then json.loads."""
    body = "\n".join(
        ln
        for ln in path.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("//")
    )
    return json.loads(body)


def _staged_tree(root: Path) -> Path:
    """A small but complete opencode_v2 harness tree on disk."""
    (root / "tool_descriptions").mkdir(parents=True)
    (root / "systemprompt.md").write_text(
        "<!-- provenance: bred by harness2 -->\nYou are a Flutter and Dart expert.\n",
        encoding="utf-8",
    )
    (root / "guardrails.md").write_text(
        "# Rules\nNever commit to git.\n"
        "- When a Dart task needs a workflow, load the `demo` skill.\n",
        encoding="utf-8",
    )
    (root / "LongTermMEMORY.md").write_text("This machine runs macOS.\n", encoding="utf-8")
    (root / "tool_descriptions" / "tool_guidance.md").write_text(
        "Prefer the dart-mcp tools over shell.\n", encoding="utf-8"
    )
    skill = root / "skills" / "demo"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: demo workflow\n---\nDo the demo.\n", encoding="utf-8"
    )
    (skill / "scripts" / "run.py").write_text("print('demo')\n", encoding="utf-8")
    (root / "sub_agents" / "worker").mkdir(parents=True)
    (root / "sub_agents" / "worker" / "AGENT.md").write_text(
        "---\ndescription: does delegated work\n---\nWork carefully.\n", encoding="utf-8"
    )
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "helper.py").write_text("print('help')\n", encoding="utf-8")
    (root / "scripts" / "_private.py").write_text("print('skip me')\n", encoding="utf-8")
    return root


def _tree_dict() -> dict:
    return {
        "systemprompt.md": "You are a Flutter expert.",
        "guardrails.md": (
            "Never commit.\n- When a task needs the demo workflow, load the `demo` skill.\n"
        ),
        "LongTermMEMORY.md": "macOS.",
        "tool_descriptions/tool_guidance.md": "Prefer dart-mcp.",
        "skills/demo/SKILL.md": "---\nname: demo\ndescription: demo workflow\n---\nBody\n",
        "sub_agents/worker/AGENT.md": (
            "---\nmode: subagent\ndescription: delegated work\n---\nBody\n"
        ),
        "scripts/helper.py": "print('help')\n",
    }


class SurfaceTests(unittest.TestCase):
    def test_surface_shape(self):
        self.assertEqual(OPENCODE_V2_SURFACE.name, "opencode_v2")
        self.assertEqual(
            OPENCODE_V2_SURFACE.always_on,
            (
                "systemprompt.md",
                "guardrails.md",
                "LongTermMEMORY.md",
                "tool_descriptions/tool_guidance.md",
            ),
        )
        self.assertIsNone(OPENCODE_V2_SURFACE.plugin_dir)
        self.assertIsNone(OPENCODE_V2_SURFACE.hooks_file)
        self.assertTrue(OPENCODE_V2_SURFACE.subagent_requires_mode)
        self.assertEqual(OPENCODE_V2_SURFACE.skill_name_rule, "must_match")
        self.assertEqual(OPENCODE_V2_SURFACE.autotrigger_file, "guardrails.md")

    def test_validate_accepts_skills_scripts_subagents(self):
        census = HT.validate(OPENCODE_V2_SURFACE, _tree_dict())
        self.assertEqual(census["skills"], 1)
        self.assertEqual(census["sub_agents"], 1)
        self.assertEqual(census["scripts"], 1)
        self.assertNotIn("plugins", census)

    def test_validate_rejects_plugin_dir(self):
        # plugin_dir=None: plugin/* is off the surface entirely.
        self.assertFalse(HT.is_allowed(OPENCODE_V2_SURFACE, "plugin/hooks.ts"))
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "plugin").mkdir()
            (d / "plugin" / "hooks.ts").write_text("export default {}\n", encoding="utf-8")
            (d / "systemprompt.md").write_text("x\n", encoding="utf-8")
            rejected: list[str] = []
            read = HT.read_tree(OPENCODE_V2_SURFACE, d, rejected=rejected)
            self.assertEqual(rejected, ["plugin/hooks.ts"])
            self.assertNotIn("plugin/hooks.ts", read)

    def test_validate_enforces_skill_frontmatter_and_trigger(self):
        tree = _tree_dict()
        tree["skills/demo/SKILL.md"] = "---\nname: other\ndescription: demo\n---\n"
        with self.assertRaises(ValueError):
            HT.validate(OPENCODE_V2_SURFACE, tree)
        # require_skill_triggers=False for OpenCode V2: skills do NOT require a trigger in guardrails.md
        tree = _tree_dict()
        del tree["guardrails.md"]
        tree["guardrails.md"] = "Never commit.\n"
        census = HT.validate(OPENCODE_V2_SURFACE, tree)
        self.assertEqual(census["skills"], 1)
        # But description is still mandatory:
        tree["skills/demo/SKILL.md"] = "---\nname: demo\n---\n"
        with self.assertRaises(ValueError) as ctx:
            HT.validate(OPENCODE_V2_SURFACE, tree)
        self.assertIn("description:", str(ctx.exception))

    def test_validate_enforces_subagent_mode(self):
        tree = _tree_dict()
        tree["sub_agents/worker/AGENT.md"] = "---\ndescription: delegated work\n---\n"
        with self.assertRaises(ValueError) as ctx:
            HT.validate(OPENCODE_V2_SURFACE, tree)
        self.assertIn("mode: subagent", str(ctx.exception))


class RenderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_render_layout_and_instructions(self):
        staged = _staged_tree(self.root / "tree")
        render = self.root / "render"
        manifest = render_opencode_v2_tree(staged, render)

        self.assertEqual(manifest.instructions_path, render / "INSTRUCTIONS.md")
        self.assertEqual(manifest.skills_dir, render / "skills")
        self.assertEqual(manifest.agents_dir, render / "agents")
        self.assertEqual(manifest.scripts_dir, render / "scripts")
        self.assertEqual(manifest.skill_names, ("demo",))
        self.assertEqual(manifest.subagent_names, ("worker",))
        self.assertEqual(manifest.script_names, ("helper.py",))

        instructions = manifest.instructions_path.read_text(encoding="utf-8")
        for header in (
            "# System Prompt",
            "# Operating Guardrails",
            "# Tool Guidance",
            "# Long-Term Memory",
        ):
            self.assertIn(header, instructions)
        self.assertIn("You are a Flutter and Dart expert.", instructions)
        self.assertNotIn("provenance: bred by harness2", instructions)  # comment stripped
        self.assertIn("# Helper Scripts", instructions)
        self.assertIn(f"{render}/scripts/helper.py", instructions)
        self.assertNotIn("_private", instructions)

        # Skills copied intact, including sibling files.
        self.assertTrue((render / "skills" / "demo" / "SKILL.md").is_file())
        self.assertTrue((render / "skills" / "demo" / "scripts" / "run.py").is_file())
        # Subagent rendered as agents/<name>.md with mode: subagent guaranteed.
        agent = (render / "agents" / "worker.md").read_text(encoding="utf-8")
        self.assertIn("mode: subagent", agent)
        self.assertIn("Work carefully.", agent)
        # Scripts copied, underscore helpers skipped.
        self.assertTrue((render / "scripts" / "helper.py").is_file())
        self.assertFalse((render / "scripts" / "_private.py").exists())

    def test_render_script_root_and_header(self):
        staged = _staged_tree(self.root / "tree")
        render = self.root / "render"
        manifest = render_opencode_v2_tree(
            staged, render, script_root=Path("/promoted/bundle"), header="<!-- banner -->"
        )
        instructions = manifest.instructions_path.read_text(encoding="utf-8")
        self.assertTrue(instructions.startswith("<!-- banner -->"))
        self.assertIn("/promoted/bundle/scripts/helper.py", instructions)
        self.assertNotIn(f"{render}/scripts/helper.py", instructions)


class RolloutConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_write_rollout_config(self):
        staged = _staged_tree(self.root / "tree")
        render = self.root / "render"
        manifest = render_opencode_v2_tree(staged, render)
        workspace = self.root / "ws"
        workspace.mkdir()
        runtime_cfg = {
            "solver_steps": 42,
            "deny_shell_patterns": ["git commit *", "git push *", "killall *"],
            "extra_read_roots": ["/opt/extra"],
            "mcp": {
                "servers": {
                    "dart-mcp": {
                        "enabled": True,
                        "type": "local",
                        "command": ["dart", "mcp-server"],
                    },
                    "off-server": {"enabled": False, "command": ["nope"]},
                }
            },
        }
        xdg = self.root / "xdg" / "config"
        path = write_rollout_config(
            xdg, manifest, runtime_cfg=runtime_cfg, workspace=workspace, render_dir=render
        )
        self.assertEqual(path, xdg / "opencode" / "opencode.jsonc")
        cfg = _load_jsonc(path)

        self.assertEqual(cfg["$schema"], "https://opencode.ai/config.json")
        self.assertEqual(cfg["instructions"], [str(manifest.instructions_path)])
        self.assertEqual(cfg["skills"], [str(manifest.skills_dir)])
        self.assertEqual(cfg["agents"], {"build": {"steps": 42}})
        self.assertIs(cfg["snapshots"], False)
        self.assertEqual(
            cfg["mcp"]["servers"]["dart-mcp"], {"type": "local", "command": ["dart", "mcp-server"]}
        )
        self.assertNotIn("off-server", cfg["mcp"]["servers"])

        perms = cfg["permissions"]
        # Ambient skill isolation: deny * first, then allow exactly the manifest's skills.
        deny_all = {"action": "skill", "resource": "*", "effect": "deny"}
        allow_demo = {"action": "skill", "resource": "demo", "effect": "allow"}
        self.assertIn(deny_all, perms)
        self.assertIn(allow_demo, perms)
        self.assertLess(perms.index(deny_all), perms.index(allow_demo))
        # Filesystem fencing: deny everything external, then allow read roots + workspace.
        ext_deny = {"action": "external_directory", "resource": "*", "effect": "deny"}
        self.assertIn(ext_deny, perms)
        self.assertIn(
            {"action": "external_directory", "resource": f"{render}/*", "effect": "allow"}, perms
        )
        self.assertIn(
            {"action": "external_directory", "resource": "/tmp/*", "effect": "allow"}, perms
        )
        self.assertIn(
            {"action": "external_directory", "resource": f"{workspace}/*", "effect": "allow"},
            perms,
        )
        self.assertIn(
            {"action": "external_directory", "resource": "/opt/extra/*", "effect": "allow"}, perms
        )
        self.assertLess(
            perms.index(ext_deny),
            perms.index(
                {"action": "external_directory", "resource": f"{render}/*", "effect": "allow"}
            ),
        )
        # Read-only external roots deny edit; the workspace stays writable.
        self.assertTrue(
            any(
                p["action"] == "edit"
                and p["effect"] == "deny"
                and p["resource"].startswith(str(render))
                for p in perms
            )
        )
        self.assertIn({"action": "edit", "resource": f"{workspace}/**", "effect": "allow"}, perms)
        # Deterministic shell guardrails.
        for pattern in ("git commit *", "git push *", "killall *"):
            self.assertIn({"action": "shell", "resource": pattern, "effect": "deny"}, perms)

    def test_write_rollout_config_minimal_runtime(self):
        staged = _staged_tree(self.root / "tree")
        render = self.root / "render"
        manifest = render_opencode_v2_tree(staged, render)

        class RuntimeCfg:  # attribute-style runtime config also works
            solver_steps = 7

        path = write_rollout_config(
            self.root / "xdg",
            manifest,
            runtime_cfg=RuntimeCfg(),
            workspace=self.root,
            render_dir=render,
        )
        cfg = _load_jsonc(path)
        self.assertEqual(cfg["agents"], {"build": {"steps": 7}})
        self.assertNotIn("mcp", cfg)
        self.assertEqual(
            cfg["permissions"][0], {"action": "skill", "resource": "*", "effect": "deny"}
        )


class ParseV2EventsTests(unittest.TestCase):
    def test_fixture_trajectory_and_telemetry(self):
        parsed = parse_v2_events(FIXTURE, obs_trunc=50_000, max_chars=200_000)
        t = parsed.telemetry
        self.assertGreater(t["steps"], 0)
        self.assertEqual(t["steps"], 6)
        # 4 shell tool calls (2 denied commits + git status + 1 denied retry); the ambient
        # `execute` call renders but is not an agent tool call.
        self.assertEqual(t["tool_calls"], 4)
        # 2 git commit permission denials + 1 retry denial.
        self.assertEqual(t["tool_errors"], 3)
        self.assertGreater(t["tokens"]["total"], 0)
        self.assertEqual(t["tokens"]["input"], 6551)
        self.assertEqual(t["tokens"]["output"], 400)
        self.assertEqual(t["tokens"]["reasoning"], 778)
        self.assertEqual(t["tokens"]["cache_read"], 43520)
        self.assertEqual(t["tokens"]["cache_write"], 0)
        self.assertEqual(t["tokens"]["total"], 51249)
        self.assertEqual(t["cost_usd"], 0.0)
        self.assertEqual(t["errors"], [])

        traj = parsed.trajectory
        self.assertIn('[ACTION] shell("git commit -m foo")', traj)
        self.assertIn("[OBSERVATION ERROR] Permission denied: shell", traj)
        self.assertIn('[ACTION] shell("git status")', traj)
        self.assertIn("[OBSERVATION] On branch main", traj)
        self.assertIn("[ASSISTANT]", traj)
        self.assertNotIn("[THINKING]", traj)  # the fixture has no reasoning parts

    def test_truncation_and_args_clip(self):
        parsed = parse_v2_events(FIXTURE, obs_trunc=10, max_chars=200, args_trunc=5)
        self.assertIn("…(+", parsed.trajectory)  # max_chars truncation marker
        self.assertLess(len(parsed.trajectory), 300)
        self.assertIn('[ACTION] shell("git …', parsed.trajectory)  # args clipped to 5 chars

    def test_missing_file(self):
        parsed = parse_v2_events(self.root / "nope.jsonl", obs_trunc=100, max_chars=1000)
        self.assertIn("failed to read trajectory", parsed.trajectory)
        self.assertEqual(parsed.telemetry["steps"], 0)

    def test_assistant_text(self):
        text = assistant_text(FIXTURE)
        self.assertIn("I'll run that git commit command for you.", text)
        self.assertIn("The command was rejected by the permission system.", text)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)


class SubstrateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_substrate_like_protocol(self):
        sub = OpencodeV2Substrate()
        self.assertEqual(sub.name, "oc2")
        self.assertIs(sub.surface(), OPENCODE_V2_SURFACE)
        self.assertIsInstance(sub, SubstrateLike)

    def test_materialise_renders_bundle(self):
        staged = _staged_tree(self.root / "tree")
        spec = Mock(install_mode="xdg_config_v2")
        sub = OpencodeV2Substrate()
        install = sub.materialise(staged, spec, {"file:notes.md": "hello\n"})
        try:
            self.assertTrue(install.staging_dir.is_dir())
            self.assertEqual(install.extras["install_mode"], "xdg_config_v2")
            render_dir = Path(install.extras["render_dir"])
            self.assertTrue((render_dir / "INSTRUCTIONS.md").is_file())
            self.assertTrue((render_dir / "skills" / "demo" / "SKILL.md").is_file())
            self.assertTrue((render_dir / "agents" / "worker.md").is_file())
            self.assertTrue((render_dir / "scripts" / "helper.py").is_file())
            self.assertEqual((install.staging_dir / "notes.md").read_text(), "hello\n")
            self.assertTrue(install.fingerprint)
        finally:
            shutil.rmtree(install.staging_dir, ignore_errors=True)

    def test_materialise_rejects_other_modes(self):
        staged = _staged_tree(self.root / "tree")
        with self.assertRaises(ValueError):
            OpencodeV2Substrate().materialise(staged, Mock(install_mode="workspace_config"), {})

    def test_read_trajectory_uses_v2_parser(self):
        traj = OpencodeV2Substrate().read_trajectory(FIXTURE, obs_trunc=50_000, max_chars=200_000)
        self.assertIn('[ACTION] shell("git commit -m foo")', traj)
        self.assertIn("[OBSERVATION ERROR] Permission denied: shell", traj)


class ConfigAndSpecWiringTests(unittest.TestCase):
    def test_config_values(self):
        self.assertEqual(config.FLUTTER_DIR, config.ROOT / "gym" / "flutter")
        self.assertEqual(config.OPENCODE_BIN, "opencode")  # default when env unset
        self.assertIn("OPENROUTER_API_KEY", config.SCRUB_ENV)
        self.assertEqual(
            config.provider_keys("openrouter/mistralai/mistral-large-4-0#high"),
            ("OPENROUTER_API_KEY",),
        )
        self.assertEqual(config.PROPOSER_MODEL_BY_CHANNEL["opencode_v2"], config.IMPROVER_MODEL)

    def test_scrub_env_drops_openrouter_key_unless_kept(self):
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-x", "PATH": "/usr/bin"}):
            self.assertNotIn("OPENROUTER_API_KEY", config.scrub_env())
            kept = config.scrub_env(keep=config.provider_keys("openrouter/m"))
            self.assertEqual(kept["OPENROUTER_API_KEY"], "sk-or-x")

    def test_channel_resolution(self):
        self.assertIn("opencode_v2", CHANNELS)
        spec = resolve_channel_model("opencode_v2", "openrouter/google/gemini-4-neon#xhigh")
        self.assertEqual(spec.kind, "opencode_v2")
        self.assertEqual(spec.model, "openrouter/google/gemini-4-neon#xhigh")
        with self.assertRaises(ValueError):
            resolve_channel_model("opencode_v2", "bare-model-id")
        with self.assertRaises(ValueError):
            resolve_channel_model("opencode", "bare-model-id")

    def test_prompt_pack_and_install_mode_and_judge_flag(self):
        BenchPrompts(work="do the work", prompt_pack="breed")
        with self.assertRaises(ValueError):
            BenchPrompts(work="do the work", prompt_pack="nope")
        self.assertIn("xdg_config_v2", INSTALL_MODES)
        base = BenchSpec(
            name="t",
            runs_root=Path("/tmp/x"),
            install_mode="xdg_config_v2",
            prompts=BenchPrompts(work="w"),
            channels={
                "proposer": ChannelSpec("opencode_v2", "openrouter/m"),
                "selector": ChannelSpec("opencode_v2", "openrouter/m"),
            },
        )
        self.assertTrue(base.needs_judge_model)


class ProposerOpencodeV2Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.spec = ChannelSpec("opencode_v2", "openrouter/mistralai/mistral-large-4-0#high")
        self.proposer = Proposer(self.spec, audit_dir=self.root / "audit")

    def test_env_keeps_openrouter_key_and_skips_vertex_vars(self):
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "sk-or-test", "HARNESS2_JUDGE_API_KEY": "secret"},
        ):
            env = self.proposer.env()
        self.assertEqual(env["OPENROUTER_API_KEY"], "sk-or-test")
        self.assertNotIn("HARNESS2_JUDGE_API_KEY", env)
        self.assertNotIn("GOOGLE_VERTEX_PROJECT", env)
        self.assertNotIn("VERTEXAI_LOCATION", env)

    def test_call_dispatches_to_opencode_v2(self):
        with patch.object(Proposer, "_opencode_v2", return_value=("the reply", 1.5, "")) as handler:
            reply = self.proposer.call(
                "Do the thing.", None, "v2-dispatch", harvest="context/harness"
            )
        self.assertTrue(reply.ok)
        self.assertEqual(reply.text, "the reply")
        self.assertEqual(reply.cost_usd, 1.5)
        self.assertEqual(reply.channel, "opencode_v2")
        handler.assert_called_once()
        args = handler.call_args.args
        self.assertEqual(args[1], "Do the thing.")  # mission
        self.assertEqual(args[3], self.spec.timeout)  # wall
        self.assertEqual(args[4], "context/harness")  # harvest

    def test_opencode_v2_argv_env_and_isolation(self):
        fixture = FIXTURE.read_text(encoding="utf-8")
        tmp = self.root / "sess"
        tmp.mkdir()
        with (
            patch.object(config, "OPENCODE_BIN", "/fake/opencode"),
            patch("harness2.core.proposer.openrouter_key_from_db", return_value="") as db_key,
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-env"}),
            patch("harness2.core.proposer.subprocess.run") as run,
        ):
            run.return_value = Mock(returncode=0, stdout=fixture, stderr="")
            text, cost, err = self.proposer._opencode_v2(tmp, "Do the thing.", "", 60)
        self.assertIn("git commit", text)  # assistant text from parsed V2 events
        self.assertEqual(err, "")
        self.assertEqual(cost, 0.0)

        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "/fake/opencode")
        for flag in ("run", "--standalone", "--auto", "--archived"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--format") + 1], "json")
        # The #variant rides verbatim inside --model (no --variant flag on V2).
        self.assertEqual(
            cmd[cmd.index("--model") + 1], "openrouter/mistralai/mistral-large-4-0#high"
        )
        self.assertNotIn("--variant", cmd)
        self.assertNotIn(str(config.BUN), cmd)

        env = run.call_args.kwargs["env"]
        self.assertEqual(env["OPENROUTER_API_KEY"], "sk-or-env")
        self.assertEqual(env["OPENCODE_DB"], ":memory:")
        self.assertTrue(env["XDG_CONFIG_HOME"].endswith(".oc_xdg/config"))
        self.assertTrue(env["XDG_DATA_HOME"].endswith(".oc_xdg/data"))
        self.assertTrue(env["XDG_STATE_HOME"].endswith(".oc_xdg/state"))
        self.assertEqual(run.call_args.kwargs["cwd"], tmp)
        db_key.assert_not_called()  # env key present, so no db fallback

        self.assertEqual((tmp / "MISSION.md").read_text(encoding="utf-8"), "Do the thing.")
        self.assertTrue((tmp / "events.jsonl").is_file())
        jsonc = _load_jsonc(tmp / ".oc_xdg" / "config" / "opencode" / "opencode.jsonc")
        self.assertEqual(jsonc["agents"]["build"]["steps"], self.spec.steps)
        perms = jsonc["permissions"]
        self.assertIn({"action": "skill", "resource": "*", "effect": "deny"}, perms)
        self.assertIn({"action": "external_directory", "resource": "*", "effect": "deny"}, perms)
        self.assertIn({"action": "edit", "resource": f"{tmp}/**", "effect": "allow"}, perms)

    def test_call_uses_db_auth_fallback_when_env_key_missing(self):
        fixture = FIXTURE.read_text(encoding="utf-8")
        tmp = self.root / "sess2"
        tmp.mkdir()
        with (
            patch.object(config, "OPENCODE_BIN", "opencode"),
            patch(
                "harness2.core.proposer.openrouter_key_from_db", return_value="sk-or-db"
            ) as db_key,
            patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}),
            patch("harness2.core.proposer.subprocess.run") as run,
        ):
            run.return_value = Mock(returncode=0, stdout=fixture, stderr="")
            self.proposer._opencode_v2(tmp, "Mission.", "", 60)
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["OPENROUTER_API_KEY"], "sk-or-db")
        db_key.assert_called_once()
        db_path = db_key.call_args.args[0]
        self.assertEqual(db_path, Path.home() / ".local" / "share" / "opencode" / "opencode.db")

    def test_answer_md_wins_over_events(self):
        with (
            patch.object(config, "OPENCODE_BIN", "opencode"),
            patch("harness2.core.proposer.openrouter_key_from_db", return_value=""),
            patch("harness2.core.proposer.subprocess.run") as run,
        ):
            run.return_value = Mock(
                returncode=0, stdout=FIXTURE.read_text(encoding="utf-8"), stderr=""
            )
            tmp = self.root / "sess"
            (tmp / "output").mkdir(parents=True)
            (tmp / "output" / "answer.md").write_text("THE ANSWER\n", encoding="utf-8")
            text, cost, err = self.proposer._opencode_v2(tmp, "mission", "", 60)
        self.assertEqual(text, "THE ANSWER\n")
        self.assertEqual(err, "")
        self.assertEqual(cost, 0.0)  # fixture step-finish costs sum to 0

    def test_openrouter_key_from_db(self):
        db = self.root / "opencode.db"
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE auth (id TEXT, key TEXT)")
        con.execute("INSERT INTO auth VALUES ('openrouter', 'sk-or-v1-abc')")
        con.commit()
        con.close()
        self.assertEqual(openrouter_key_from_db(db), "sk-or-v1-abc")
        self.assertEqual(openrouter_key_from_db(self.root / "missing.db"), "")


if __name__ == "__main__":
    unittest.main()
