"""Exercise the API adapter, Unity and artifact export with an in-process transport."""

import argparse
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI

from unity_workbench import cli

ROOT = Path(__file__).resolve().parents[1]


def function_call(name: str, arguments: dict, call_id: str) -> dict:
    return {"type": "function_call", "id": f"fc_{call_id}", "call_id": call_id,
            "name": name, "arguments": json.dumps(arguments), "status": "completed"}


def message(text: str) -> dict:
    return {"type": "message", "id": "msg_fixture", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "annotations": [], "text": text}]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", required=True, type=Path, help="Path to the release's streak.patch")
    parser.add_argument("--unity", required=True, type=Path)
    parser.add_argument("--runs", required=True, type=Path)
    args = parser.parse_args()
    patch_text = args.patch.read_text(encoding="utf-8")
    requests = []

    def fixture(request):
        payload = json.loads(request.content)
        assert payload["model"] == "gpt-6.2-sol"
        assert payload["store"] is False
        requests.append(payload)
        match len(requests):
            case 1:
                output = [function_call("read_file",
                          {"path": "Assets/Scripts/PilotState.cs", "start_line": 1}, "read")]
            case 2:
                evidence = next(item for item in payload["input"] if item.get("type") == "function_call_output")
                assert evidence["call_id"] == "read" and "PilotState" in evidence["output"]
                output = [message(json.dumps({"summary": "Show the five-dodge milestone",
                          "steps": ["Apply the published streak patch"],
                          "acceptance": ["Compilation and PlayMode tests pass"]}))]
            case 3:
                output = [function_call("apply_patch", {"patch": patch_text}, "edit")]
            case 4:
                evidence = next(item for item in payload["input"] if item.get("type") == "function_call_output")
                assert evidence["call_id"] == "edit" and json.loads(evidence["output"])["ok"]
                output = [message("Applied the published patch to the run copy.")]
            case 5:
                evidence = json.loads(payload["input"][0]["content"])
                assert payload["text"]["format"]["name"] == "implementation_review"
                assert evidence["unity_checks"][-1]["operation"] == "build"
                assert all(check["ok"] for check in evidence["unity_checks"])
                output = [message(json.dumps({"summary": "Local transport verified the review payload.",
                                               "findings": [], "unverified": ["Live model review"]}))]
            case _:
                raise AssertionError("Unexpected offline API request")
        return httpx.Response(200, json={"id": f"resp_{len(requests)}", "created_at": 1,
                                         "object": "response", "model": payload["model"],
                                         "status": "completed", "output": output})

    arguments = [sys.argv[0], "--backend", "api", "--review", "--approval-stdin", "--repairs", "0",
                 "--project", str(ROOT / "demo/SignalDodge"), "--unity", str(args.unity.resolve()),
                 "--runs", str(args.runs.resolve()), "--task", "Show the five-dodge HUD milestone."]
    with httpx.Client(transport=httpx.MockTransport(fixture)) as client:
        api = OpenAI(api_key="local-fixture", http_client=client, max_retries=0)
        with (patch("unity_workbench.agent.OpenAI", return_value=api),
              patch.dict("os.environ", {"OPENAI_API_KEY": "local-fixture"}),
              patch.object(sys, "argv", arguments),
              patch.object(sys, "stdin", io.StringIO("y\n"))):
            result = cli.main()
    if result == 0:
        assert len(requests) == 5
    print(f"API adapter requests handled locally: {len(requests)}. Live OpenAI requests: 0.")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
