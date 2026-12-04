import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from openai import OpenAI

from unity_workbench.agent import Agent
from unity_workbench.evaluation import summarize
from unity_workbench.knowledge import retrieve
from unity_workbench.planning import parallel_plan
from unity_workbench.project_tools import ProjectTools
from unity_workbench.review import assess
from unity_workbench.unity import Unity
from unity_workbench.web import LocalRun, handler_for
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


    def test_evaluation_keeps_configurations_separate(self):
        reports = []
        for effort in ("low", "medium"):
            report = self.workspace.artifacts / (effort + ".json")
            report.write_text(json.dumps({
                "mode": "agent", "case_id": "streak-contract", "backend": "codex",
                "configuration": effort, "baseline_tree": "same-tree", "status": "passed",
                "elapsed_seconds": 80, "approval_wait_seconds": 10,
                "attempts": [{"checks": [{"ok": True, "operation": "playmode",
                                          "independent_check": {"result": "Passed"}}]}],
            }))
            reports.append(report)
        results = summarize(reports)["results"]
        self.assertEqual([entry["configuration"] for entry in results], ["low", "medium"])
        self.assertEqual(results[0]["median_seconds_excluding_approval"], 70)
        self.assertEqual(results[0]["independent_checks_passed"], 1)

    def test_planner_and_qa_overlap(self):
        barrier = threading.Barrier(2, timeout=5)

        class AgentDouble:
            def run(self, prompt, *, planning, qa_planning):
                assert prompt == "Reset the round"
                assert planning != qa_planning
                barrier.wait()
                return json.dumps({"role": "qa" if qa_planning else "plan"})

        plan, quality, _ = parallel_plan(AgentDouble(), "Reset the round")
        self.assertEqual(plan, {"role": "plan"})
        self.assertEqual(quality, {"role": "qa"})

    def test_scenario_rejects_regular_expression_input(self):
        with self.assertRaisesRegex(ValueError, "fully qualified"):
            self.tools.run_gameplay_scenario("Tests.*")

    def test_scenario_checks_the_exact_case_and_extracts_state(self):
        result = self.workspace.artifacts / "results.xml"
        result.write_text(
            '<test-run passed="1" failed="0" result="Passed">'
            '<test-case fullname="Game.Round" result="Passed"><output>'
            'Unrelated log\nWORKBENCH_STATE {"phase":"reset","score":0,"alive":true}\n'
            'WORKBENCH_STATE invalid\n</output></test-case></test-run>'
        )
        status = {"ok": True, "scenario": "Game.Round"}
        Unity._record_tests(result, status)
        self.assertTrue(status["ok"])
        self.assertEqual(self.tools.capture_game_state(str(result)), [
            {"test": "Game.Round", "state": {"phase": "reset", "score": 0, "alive": True}},
        ])
        wrong = {"ok": True, "scenario": "Game.Other"}
        Unity._record_tests(result, wrong)
        self.assertFalse(wrong["ok"])

    def test_api_round_trip_preserves_reasoning_and_tool_result(self):
        requests = []

        def transport(request):
            payload = json.loads(request.content)
            requests.append(payload)
            if len(requests) == 1:
                output = [
                    {"type": "reasoning", "id": "rs_test", "summary": [], "encrypted_content": "test"},
                    {"type": "function_call", "id": "fc_test", "call_id": "read_1",
                     "name": "read_file", "arguments": '{"path":"docs/gameplay.md","start_line":1}',
                     "status": "completed"},
                ]
            else:
                history = payload["input"]
                self.assertTrue(any(item.get("encrypted_content") == "test" for item in history))
                self.assertTrue(any(item.get("type") == "function_call_output"
                                    and item.get("call_id") == "read_1"
                                    and "dodge earns" in item["output"] for item in history))
                output = [{"type": "message", "id": "msg_test", "role": "assistant", "status": "completed",
                           "content": [{"type": "output_text", "annotations": [],
                                        "text": '{"summary":"Test plan","steps":[],"acceptance":[]}'}]}]
            return httpx.Response(200, json={"id": f"resp_{len(requests)}", "created_at": 1,
                                             "object": "response", "model": payload["model"],
                                             "status": "completed", "output": output})

        with httpx.Client(transport=httpx.MockTransport(transport)) as http:
            client = OpenAI(api_key="local-placeholder", http_client=http, max_retries=0)
            with patch("unity_workbench.agent.OpenAI", return_value=client):
                agent = Agent(self.tools, self.workspace.artifacts / "trace.jsonl")
                result = json.loads(agent.run("Inspect scoring", planning=True))
        self.assertEqual(result["summary"], "Test plan")
        self.assertEqual(len(requests), 2)

    def test_web_rejects_post_without_session_token(self):
        run = LocalRun(self.workspace.root, Path("/unused"))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(run, "session-token")) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                connection.request("POST", "/approval", body='{"approved":true}')
                response = connection.getresponse()
                self.assertEqual(response.status, 403)
                response.read()
                connection.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
