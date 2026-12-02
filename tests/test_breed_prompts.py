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

"""The `prompt_pack="breed"` pack and the `"opencode_v2"` prompt surface (plan section 3.3)."""

import unittest

from harness2.core import prompts
from harness2.core.spec import BenchPrompts

V2_TOOLS = ("`shell`", "`subagent`", "`skill`", "`read`", "`edit`", "`write`", "`glob`", "`grep`")
V2_COMPONENTS = (
    "systemprompt.md",
    "guardrails.md",
    "LongTermMEMORY.md",
    "tool_descriptions/tool_guidance.md",
    "skills/<name>/SKILL.md",
    "sub_agents/<name>/AGENT.md",
    "scripts/<name>.py",
)


def breed_bp(**overrides) -> BenchPrompts:
    fields = dict(
        work="Fix a bug in a Flutter app and verify the fix with the existing tests.",
        domain_word="flutter project",
        deliverable_word="code change",
        inv_levers="- run `dart analyze` and targeted tests before finishing",
        dom_levers="- match the repository's existing widget and state-management conventions",
        yardstick="- small scoped diff, no debug prints, verified before finishing",
        selection_lead="Prefer the candidate with the smallest fully verified change.",
        selection_checks=(
            "The change passes `dart analyze`, the existing `flutter test` suite runs green, "
            "and no `print`/`debugPrint` debris is left in the diff."
        ),
        prompt_pack="breed",
    )
    fields.update(overrides)
    return BenchPrompts(**fields)


class PromptPackBreedTests(unittest.TestCase):
    def test_breed_pack_allowed(self):
        self.assertEqual(breed_bp().prompt_pack, "breed")
        with self.assertRaises(ValueError):
            BenchPrompts(work="x", prompt_pack="unknown")

    def test_adapt_and_tts_still_allowed(self):
        self.assertEqual(BenchPrompts(work="x", prompt_pack="adapt").prompt_pack, "adapt")
        self.assertEqual(BenchPrompts(work="x", prompt_pack="tts").prompt_pack, "tts")


class OpencodeV2SurfaceTests(unittest.TestCase):
    def test_surface_registered(self):
        st = prompts._SURFACE_TEXTS["opencode_v2"]
        self.assertIs(st.surface_md, prompts._SURFACE_OPENCODE_V2)
        self.assertIs(st.tts_surface, prompts._SURFACE_OPENCODE_V2)

    def test_surface_lists_the_seven_components(self):
        for component in V2_COMPONENTS:
            self.assertIn(component, prompts._SURFACE_OPENCODE_V2)

    def test_surface_names_the_v2_tools(self):
        for tool in V2_TOOLS:
            self.assertIn(tool, prompts._SURFACE_OPENCODE_V2)

    def test_surface_drops_v1_only_rules(self):
        text = prompts._SURFACE_OPENCODE_V2
        self.assertNotIn("plugin/", text)
        self.assertNotIn("`task`", text)
        self.assertNotIn("{{", text)

    def test_scripts_live_in_the_harness_not_the_project_repo(self):
        text = prompts._SURFACE_OPENCODE_V2
        self.assertIn("project repository", text)
        self.assertIn("auto-list", text)
        self.assertIn("exact path", text.lower())

    def test_three_discarding_rules(self):
        text = prompts._SURFACE_OPENCODE_V2
        self.assertIn("THREE RULES THAT DISCARD", text)
        # rule 1: trigger line naming the skill directory verbatim in always-on text
        self.assertIn("`systemprompt.md` or `guardrails.md`", text)
        # rule 2: named helper scripts must exist in the harness tree
        self.assertIn("`scripts/<file>.py`", text)
        self.assertIn("`skills/<skill>/scripts/<file>.py`", text)
        # rule 3: deliverable shape belongs to the request
        self.assertIn("THE DELIVERABLE'S SHAPE BELONGS TO THE REQUEST", text)

    def test_inv_and_dom_templates_are_resolved(self):
        st = prompts._SURFACE_TEXTS["opencode_v2"]
        self.assertNotIn("__LOOP_LEVER__", st.inv)
        self.assertIn("guardrail or script", st.inv)
        self.assertNotIn("__TRIGGER_SENTENCE__", st.dom)
        self.assertIn("trigger line", st.dom)
        self.assertIn("`systemprompt.md` or `guardrails.md`", st.dom)


class BreedProposeTests(unittest.TestCase):
    def setUp(self):
        self.bp = breed_bp()

    def test_propose_inv_opencode_v2(self):
        text = prompts.propose(self.bp, "INV", "opencode_v2")
        for tool in V2_TOOLS:
            self.assertIn(tool, text)
        for component in V2_COMPONENTS:
            self.assertIn(component, text)
        # BREED_GENERALIZE, not GENERALIZE
        self.assertIn("hardcode app-specific", text)
        self.assertIn("cross-repository", text.lower())
        self.assertIn("LongTermMEMORY.md", text)
        self.assertIn("context/library/", text)
        self.assertIn("Single-task observations", text)
        self.assertNotIn("VERIFIED FACTS ABOUT THIS WORKSPACE", text)
        # templates resolved, V1-only content gone
        self.assertIn("guardrail or script", text)
        self.assertNotIn("__LOOP_LEVER__", text)
        self.assertNotIn("plugin/", text)

    def test_propose_dom_opencode_v2(self):
        text = prompts.propose(self.bp, "DOM", "opencode_v2")
        for tool in V2_TOOLS:
            self.assertIn(tool, text)
        self.assertIn("hardcode app-specific", text)
        self.assertIn("trigger line", text)
        self.assertNotIn("__TRIGGER_SENTENCE__", text)
        self.assertNotIn("plugin/", text)

    def test_propose_adapt_pack_keeps_generalize(self):
        text = prompts.propose(breed_bp(prompt_pack="adapt"), "INV", "opencode_v2")
        self.assertIn("VERIFIED FACTS ABOUT THIS WORKSPACE", text)
        self.assertNotIn("hardcode app-specific", text)


class BreedAggregateTests(unittest.TestCase):
    def test_aggregate_opencode_v2_breed(self):
        text = prompts.aggregate(breed_bp(), "opencode_v2")
        for component in V2_COMPONENTS:
            self.assertIn(component, text)
        # breed pack: compose focusing on generalizable components
        self.assertIn("hardcode app-specific", text)
        self.assertIn("CANONICAL", text)
        self.assertIn("unseen repositories", text)
        self.assertNotIn("plugin/", text)

    def test_aggregate_adapt_pack_has_no_breed_block(self):
        text = prompts.aggregate(breed_bp(prompt_pack="adapt"), "opencode_v2")
        self.assertNotIn("hardcode app-specific", text)
        self.assertNotIn("CANONICAL", text)


class BreedSelectTests(unittest.TestCase):
    def test_select_finals_keeps_selection_checks(self):
        bp = breed_bp()
        text = prompts.select(bp, 3, pool_kind="finals")
        # standard select(): the benchmark's own selection checks are present verbatim
        self.assertIn(bp.selection_checks.strip(), text)
        self.assertIn(bp.selection_lead.strip(), text)
        self.assertIn("candidate", text.lower())
        # the tts pack's replacement criteria must NOT leak in
        self.assertNotIn("COVERAGE. Is every", text)

    def test_select_mixed_also_standard_for_breed(self):
        bp = breed_bp()
        text = prompts.select(bp, 2, pool_kind="mixed")
        self.assertIn(bp.selection_checks.strip(), text)


if __name__ == "__main__":
    unittest.main()
