import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from unity_workbench.agent import Agent
from unity_workbench.knowledge import retrieve
from unity_workbench.project_tools import ProjectTools
from unity_workbench.review import assess
from unity_workbench.unity import Unity
from unity_workbench.workspace import create_workspace


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(directory)
        self.source = root / "source"
        for name in ("Assets", "Packages", "ProjectSettings", "docs"):
            (self.source / name).mkdir(parents=True)
        (self.source / "Packages/manifest.json").write_text("{}")
        (self.source / "ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: 2022.3.62f2\n")
        (self.source / "docs/gameplay.md").write_text("# Score\nA dodge earns one point.\n")
        self.workspace = create_workspace(self.source, root / "runs")
        self.tools = ProjectTools(Unity(self.workspace, root / "unused", "StandaloneOSX", 60))

    def test_patch_in_copy_is_visible_in_diff(self):
        patch = ("diff --git a/Assets/Proof.txt b/Assets/Proof.txt\n"
                 "new file mode 100644\n--- /dev/null\n+++ b/Assets/Proof.txt\n"
                 "@@ -0,0 +1 @@\n+hello\n")
        self.assertTrue(self.tools.apply_patch(patch)["ok"])
        self.assertIn("+hello", self.workspace.diff())
        self.assertFalse((self.source / "Assets/Proof.txt").exists())

    def test_notes_report_path_and_line(self):
        notes = retrieve(self.workspace.project, "Adjust dodge score")
        self.assertEqual(notes[0]["path"], "docs/gameplay.md")
        self.assertEqual(notes[0]["line"], 1)
        self.assertIn("one point", notes[0]["excerpt"])

    def test_critical_review_blocks(self):
        agent = Mock()
        agent.run.return_value = json.dumps({
            "summary": "Lost score updates",
            "findings": [{"severity": "critical", "path": "Assets/Pilot.cs", "detail": "No increment"}],
            "unverified": [],
        })
        result = assess(agent, "example diff", [])
        self.assertTrue(result["blocked"])
        self.assertTrue(agent.run.call_args.kwargs["reviewing"])

    def test_gpt_cost_accounts_for_cached_input(self):
        cost = Agent._cost({"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 500},
                            "output_tokens": 100})
        self.assertAlmostEqual(cost, .00205)


if __name__ == "__main__":
    unittest.main()
