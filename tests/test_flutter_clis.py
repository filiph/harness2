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

"""Unit and integration tests for Flutter breeding gym CLIs."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from harness2.cli import consolidate, eval_harnesses, promote
from harness2.core import tree as HT
from harness2.core.proposer import Reply
from harness2.substrate.opencode_v2 import OPENCODE_V2_SURFACE


class FlutterCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

        # Create a valid gen0 harness tree
        self.gen0 = self.root / "gen0"
        HT.write_tree(
            OPENCODE_V2_SURFACE,
            {
                "systemprompt.md": "Role: Flutter specialist.\n- When building widgets, load the `widget_builder` skill.\n",
                "guardrails.md": "- When analyzing performance, load the `perf_audit` skill.\n",
                "LongTermMEMORY.md": "Local machine: macOS arm64.\n",
                "tool_descriptions/tool_guidance.md": "Use shell for flutter test.\n",
                "skills/widget_builder/SKILL.md": "---\nname: widget_builder\ndescription: Build widgets\n---\nBuild clean widgets.\n",
                "skills/perf_audit/SKILL.md": "---\nname: perf_audit\ndescription: Audit performance\n---\nRun profiling.\n",
                "sub_agents/reviewer/AGENT.md": "---\nmode: subagent\ndescription: Reviews changes\n---\nReview diffs.\n",
                "scripts/check_lints.py": "#!/usr/bin/env python3\nprint('ok')\n",
            },
            self.gen0,
            stubs=False,
        )

    def test_consolidate_cli(self):
        # Build mock library directory
        lib_dir = self.root / "library" / "flutter"
        h_dir = lib_dir / "harnesses" / "task1"
        h_dir.mkdir(parents=True)
        (lib_dir / "INDEX.md").write_text("# Experience Library\n- task1: worked\n")
        (h_dir / "EXPERIENCE.md").write_text(
            "# task1\n- cue: when testing\n- lesson: use flutter test\n- evidence: worked\n"
        )
        HT.write_tree(
            OPENCODE_V2_SURFACE,
            {
                "systemprompt.md": "Role: Improved Flutter specialist.\n- When building widgets, load the `widget_builder` skill.\n",
                "guardrails.md": "",
                "LongTermMEMORY.md": "Machine: arm64\n",
                "tool_descriptions/tool_guidance.md": "",
            },
            h_dir / "harness",
            stubs=False,
        )

        out_gen1 = self.root / "gen1"
        # Mock proposer reply for consolidate
        mock_reply_tree = dict(HT.read_tree(OPENCODE_V2_SURFACE, self.gen0))
        mock_reply_tree["LongTermMEMORY.md"] = "Local machine: macOS arm64. Docker is running.\n"

        def fake_call(mission, context_dir, label, harvest=None, **kw):
            ws = Path(context_dir) / "harness"
            (ws / "LongTermMEMORY.md").write_text(
                "Local machine: macOS arm64. Docker is running.\n"
            )
            return Reply(
                label=label,
                text="<changelog>\n- modified: LongTermMEMORY.md -> added verified docker daemon fact\n</changelog>",
                ok=True,
                workspace=ws,
            )

        mock_proposer = MagicMock()
        mock_proposer.call.side_effect = fake_call

        consolidate.consolidate(
            self.gen0,
            out_gen1,
            [lib_dir],
            proposer=mock_proposer,
            force=False,
        )

        self.assertTrue((out_gen1 / "CONSOLIDATION.md").is_file())
        self.assertIn(
            "added verified docker daemon fact", (out_gen1 / "CONSOLIDATION.md").read_text()
        )
        gen1_tree = HT.read_tree(OPENCODE_V2_SURFACE, out_gen1)
        self.assertIn("Docker is running", gen1_tree["LongTermMEMORY.md"])

    def test_promote_cli(self):
        central_dest = (self.root / "central_bundle").resolve()
        promote.promote_central(self.gen0, central_dest)

        self.assertTrue((central_dest / "INSTRUCTIONS.md").is_file())
        self.assertTrue((central_dest / "skills" / "widget_builder" / "SKILL.md").is_file())
        self.assertTrue((central_dest / "agents" / "reviewer.md").is_file())
        self.assertTrue((central_dest / "scripts" / "check_lints.py").is_file())
        self.assertTrue((central_dest / "PROMOTED.json").is_file())

        # Test link_project
        app_repo = self.root / "my_flutter_app"
        app_repo.mkdir()
        (app_repo / ".opencode").mkdir()
        (app_repo / ".opencode" / "opencode.jsonc").write_text(
            json.dumps({"mcp": {"servers": {}}, "model": "test/model"}) + "\n"
        )
        # Pre-seed user agent
        (app_repo / ".opencode" / "agents").mkdir()
        (app_repo / ".opencode" / "agents" / "user_custom.md").write_text("Custom user agent\n")

        cfg_file = promote.link_project(app_repo, central_dest, include_guardrails=True)
        self.assertTrue(cfg_file.is_file())
        cfg_data = json.loads(cfg_file.read_text())
        self.assertEqual(cfg_data["model"], "test/model")
        self.assertIn(str(central_dest / "INSTRUCTIONS.md"), cfg_data["instructions"])
        self.assertIn(str(central_dest / "skills"), cfg_data["skills"])
        # Verify shell guardrails injected
        self.assertTrue(any(p.get("resource") == "git commit *" for p in cfg_data["permissions"]))
        # Verify user agent untouched and managed subagent synced
        self.assertTrue((app_repo / ".opencode" / "agents" / "user_custom.md").is_file())
        self.assertTrue((app_repo / ".opencode" / "agents" / "reviewer.md").is_file())

        # Test copy_project
        app_repo2 = self.root / "my_flutter_app2"
        app_repo2.mkdir()
        copy_cfg = promote.copy_project(app_repo2, self.gen0)
        self.assertTrue((app_repo2 / ".opencode" / "flutter-harness" / "INSTRUCTIONS.md").is_file())
        self.assertTrue(
            (
                app_repo2
                / ".opencode"
                / "flutter-harness"
                / "skills"
                / "widget_builder"
                / "SKILL.md"
            ).is_file()
        )
        copy_data = json.loads(copy_cfg.read_text())
        self.assertIn(".opencode/flutter-harness/INSTRUCTIONS.md", copy_data["instructions"])

    def test_eval_cli(self):
        harnesses_arg = [f"gen0={self.gen0}"]
        parsed = eval_harnesses.parse_harness_arg(harnesses_arg)
        self.assertIn("gen0", parsed)

        # Mock adapter execute & score
        mock_adapter = MagicMock()
        mock_adapter.spec.name = "flutter"
        mock_adapter.spec.runs_root = self.root / "runs"
        mock_adapter.tasks.return_value = ["task_a", "task_b"]
        mock_adapter.execute.return_value = self.root / "runs/rollout"
        mock_adapter.score.return_value = {
            "n_passed": 3,
            "n_criteria": 3,
            "all_pass": True,
            "metric": "deterministic",
            "telemetry": {
                "agent_wall_s": 12.5,
                "cost_usd": 0.015,
                "tokens": {"input": 1000, "output": 200, "reasoning": 50, "cache_read": 500},
                "steps": 4,
                "tool_calls": 5,
                "tool_errors": 0,
            },
        }

        with (
            patch("harness2.cli.eval_harnesses.FlutterAdapter", return_value=mock_adapter),
            patch("harness2.cli.eval_harnesses.require_ready"),
        ):
            out_eval = self.root / "eval_out"
            rc = eval_harnesses.main(
                [
                    "--bench",
                    "flutter",
                    "--harness",
                    f"gen0={self.gen0}",
                    "--tasks",
                    "task_a",
                    "--out-dir",
                    str(out_eval),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue((out_eval / "eval_report.json").is_file())
            self.assertTrue((out_eval / "eval_report.md").is_file())
            rep_data = json.loads((out_eval / "eval_report.json").read_text())
            self.assertEqual(rep_data["summaries"]["gen0"]["partial_pct"], 100.0)
            self.assertEqual(rep_data["summaries"]["gen0"]["total_usd"], 0.015)


if __name__ == "__main__":
    unittest.main()
