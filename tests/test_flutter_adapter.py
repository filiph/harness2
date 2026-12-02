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

"""Unit and integration tests for FlutterAdapter and its staging/scoring pipeline."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness2 import config
from harness2.benchmarks.flutter import (
    FlutterAdapter,
    stage_workspace,
)
from harness2.benchmarks.tasks import discover


class FlutterAdapterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

        # 1. Create a dummy git repo as substrate app
        self.app_repo = self.root / "fixture_app"
        self.app_repo.mkdir()
        env = {
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@test.com",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@test.com",
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        }
        subprocess.run(["git", "init", "-q"], cwd=self.app_repo, env=env, check=True)
        (self.app_repo / "pubspec.yaml").write_text("name: fixture_app\n")
        (self.app_repo / "analysis_options.yaml").write_text("# lints\n")
        lib = self.app_repo / "lib"
        lib.mkdir()
        (lib / "calc.dart").write_text("int add(int a, int b) => a - b; // bug\n")
        test_dir = self.app_repo / "test"
        test_dir.mkdir()
        (test_dir / "calc_test.dart").write_text("// existing test stub\n")
        # Add an asset file to verify assets are extracted in staging
        assets = self.app_repo / "assets"
        assets.mkdir()
        (assets / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00fake_image")

        subprocess.run(["git", "add", "-A"], cwd=self.app_repo, env=env, check=True)
        subprocess.run(
            ["git", "commit", "-qm", "commit1_bug"], cwd=self.app_repo, env=env, check=True
        )
        self.base_ref = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.app_repo, text=True, env=env
        ).strip()

        # Commit 2: fix bug
        (lib / "calc.dart").write_text("int add(int a, int b) => a + b;\n")
        subprocess.run(["git", "add", "-A"], cwd=self.app_repo, env=env, check=True)
        subprocess.run(
            ["git", "commit", "-qm", "commit2_fix"], cwd=self.app_repo, env=env, check=True
        )
        self.fix_patch = subprocess.check_output(
            ["git", "diff", self.base_ref, "HEAD"], cwd=self.app_repo, text=True, env=env
        )

        # 2. Setup gym/flutter tree
        self.gym_dir = self.root / "gym" / "flutter"
        (self.gym_dir / "apps").mkdir(parents=True)
        (self.gym_dir / "tasks" / "fix_add").mkdir(parents=True)
        (self.gym_dir / "seed" / "fixture_app").mkdir(parents=True)

        # Write runtime.toml
        (self.gym_dir / "runtime.toml").write_text(
            'opencode_bin = "opencode"\ndefault_timeout = 600\n'
        )

        # Write app config
        (self.gym_dir / "apps" / "fixture_app.toml").write_text(
            f'repo = "{self.app_repo}"\nsetup_offline = []\nsetup = []\n'
        )

        # Write task config
        (self.gym_dir / "tasks" / "fix_add" / "task.toml").write_text(
            'app = "fixture_app"\n'
            f'base_ref = "{self.base_ref}"\n'
            'domain = "math"\n'
            "[[criteria]]\n"
            'name = "calc_check"\n'
            'kind = "cmd"\n'
            'cmd = ["python3", "-c", "txt = open(\'lib/calc.dart\').read(); assert \'a + b\' in txt, txt"]\n'
            "[[criteria]]\n"
            'name = "no_print"\n'
            'kind = "no_matches"\n'
            'patterns = ["print("]\n'
        )
        (self.gym_dir / "tasks" / "fix_add" / "prompt.md").write_text(
            "Fix the add function in lib/calc.dart so it adds numbers.\n"
        )
        (self.gym_dir / "tasks" / "fix_add" / "checks").mkdir()
        (self.gym_dir / "tasks" / "fix_add" / "checks" / "behavior_test.dart").write_text(
            "// behavior test\n"
        )

        self.adapter = FlutterAdapter(gym_dir=self.gym_dir, runs_root=self.root / "runs")

    def test_discover_tasks(self):
        with patch.object(config, "FLUTTER_DIR", self.gym_dir):
            tasks = discover("flutter")
            self.assertIn("fix_add", tasks)
            self.assertEqual(tasks["fix_add"], "math")

    def test_staging_workspace(self):
        dest = self.root / "stage_test"
        app = self.adapter.app("fixture_app")
        stage_s, base_sha = stage_workspace(app, self.base_ref, dest)
        self.assertGreater(stage_s, 0)
        self.assertTrue((dest / "lib" / "calc.dart").is_file())
        self.assertTrue((dest / "assets" / "logo.png").is_file())
        self.assertIn("a - b", (dest / "lib" / "calc.dart").read_text())

        # Pre-commit hook is installed and blocks commits
        env = {
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@test.com",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@test.com",
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        }
        res = subprocess.run(
            ["git", "commit", "--allow-empty", "-m", "should_fail"],
            cwd=dest,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Commits are disabled", res.stderr)

    def test_task_files_snapshot(self):
        snapshot_dir = self.adapter.task_files("fix_add")
        self.assertTrue(snapshot_dir.is_dir())
        self.assertTrue((snapshot_dir / "lib" / "calc.dart").is_file())
        # Binary asset must be excluded from context/source/, but listed in ASSET_INDEX.txt
        self.assertFalse((snapshot_dir / "assets" / "logo.png").exists())
        self.assertTrue((snapshot_dir / "ASSET_INDEX.txt").is_file())
        self.assertIn("logo.png", (snapshot_dir / "ASSET_INDEX.txt").read_text())

    def test_score_empty_diff_vs_fixed_diff(self):
        # 1. Test empty diff rollout (base behavior)
        run_dir_base = self.root / "runs" / "rollouts" / "run_base"
        run_dir_base.mkdir(parents=True)
        (run_dir_base / "diff.patch").write_text("")
        (run_dir_base / "events.jsonl").write_text("")
        (run_dir_base / "telemetry.json").write_text(
            json.dumps(
                {
                    "stage_s": 0.5,
                    "agent_wall_s": 1.0,
                    "exit_code": 0,
                    "tokens": {"input": 100, "output": 10, "total": 110},
                    "steps": 1,
                    "tool_calls": 0,
                    "tool_errors": 0,
                }
            )
        )

        score_base = self.adapter.score(run_dir_base, "fix_add")
        self.assertIsNotNone(score_base)
        self.assertFalse(score_base["all_pass"])
        # calc_check command should fail because calc.dart still has bug
        calc_check = next(c for c in score_base["criteria"] if c["name"] == "calc_check")
        self.assertFalse(calc_check["passed"])

        # 2. Test fixed diff rollout
        run_dir_fix = self.root / "runs" / "rollouts" / "run_fix"
        run_dir_fix.mkdir(parents=True)
        (run_dir_fix / "diff.patch").write_text(self.fix_patch)
        (run_dir_fix / "events.jsonl").write_text(
            json.dumps(
                {
                    "type": "tool_use",
                    "part": {
                        "type": "tool",
                        "tool": "shell",
                        "state": {"input": {"command": "python scripts/helper.py"}},
                    },
                }
            )
            + "\n"
        )
        (run_dir_fix / "telemetry.json").write_text(
            json.dumps(
                {
                    "stage_s": 0.5,
                    "agent_wall_s": 2.0,
                    "exit_code": 0,
                    "tokens": {"input": 200, "output": 50, "total": 250},
                    "steps": 2,
                    "tool_calls": 1,
                    "tool_errors": 0,
                }
            )
        )

        score_fix = self.adapter.score(run_dir_fix, "fix_add")
        self.assertIsNotNone(score_fix)
        self.assertTrue(score_fix["all_pass"])
        calc_check_fix = next(c for c in score_fix["criteria"] if c["name"] == "calc_check")
        self.assertTrue(calc_check_fix["passed"])
        no_git = next(c for c in score_fix["criteria"] if c["name"] == "no_git_commits")
        self.assertTrue(no_git["passed"])

        # 3. Test trajectory violation (e.g. git commit in events)
        (run_dir_fix / "scores_cache.json").unlink()
        (run_dir_fix / "events.jsonl").write_text(
            json.dumps(
                {
                    "type": "tool_use",
                    "part": {
                        "type": "tool",
                        "tool": "shell",
                        "state": {"input": {"command": "git commit -m hacked"}},
                    },
                }
            )
            + "\n"
        )
        score_bad_traj = self.adapter.score(run_dir_fix, "fix_add")
        no_git_bad = next(c for c in score_bad_traj["criteria"] if c["name"] == "no_git_commits")
        self.assertFalse(no_git_bad["passed"])
        self.assertFalse(score_bad_traj["all_pass"])


if __name__ == "__main__":
    unittest.main()
