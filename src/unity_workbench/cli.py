"""Command line entry point for Unity Agent Workbench."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from openai import OpenAIError

from .agent import MODEL, Agent
from .codex_agent import CodexAgent
from .knowledge import retrieve
from .planning import parallel_plan
from .project_tools import ProjectTools
from .review import assess
from .unity import BUILD_TARGETS, Unity
from .workspace import create_workspace


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="Unity project directory")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--task", help="Describe the requested change")
    mode.add_argument("--verify-only", action="store_true",
                      help="Compile, test and build a project copy without calling OpenAI")
    mode.add_argument("--scenario", help="Run one fully qualified Unity PlayMode test without a model")
    parser.add_argument("--backend", choices=("api", "codex"), default="api",
                        help="Agent backend for --task")
    parser.add_argument("--codex", default="codex", help="Codex CLI executable")
    parser.add_argument("--codex-effort", choices=("low", "medium", "high"),
                        help="Override the reasoning effort in Codex mode")
    parser.add_argument("--unity", type=Path, required=True, help="Unity Editor executable")
    parser.add_argument("--runs", type=Path, default=Path(".workbench"), help="Output directory")
    parser.add_argument("--target", choices=BUILD_TARGETS, default="StandaloneOSX")
    parser.add_argument("--tests", choices=("editmode", "playmode", "both"), default="playmode")
    parser.add_argument("--timeout", type=_positive, default=600, help="Seconds per Unity invocation")
    parser.add_argument("--api-budget-usd", type=float, default=2,
                        help="Stop further API calls after estimated spending reaches this amount")
    parser.add_argument("--approval-stdin", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--case-id", help="Label the resulting report with a benchmark case ID")
    parser.add_argument("--parallel-plan", action="store_true",
                        help="Run read-only implementation and test planning concurrently in Codex mode")
    parser.add_argument("--review", action="store_true", help="Review agent changes after Unity checks")
    parser.add_argument("--review-diff", type=Path,
                        help="Review an existing patch after --verify-only Unity checks")
    parser.add_argument("--repairs", type=int, choices=range(3), default=1)
    options = parser.parse_args()
    if not math.isfinite(options.api_budget_usd) or options.api_budget_usd <= 0:
        parser.error("--api-budget-usd must be finite and positive")
    if options.codex_effort and options.backend != "codex":
        parser.error("--codex-effort requires --backend codex")
    if options.parallel_plan and (options.backend != "codex" or not options.task):
        parser.error("--parallel-plan requires a Codex task run")
    if options.review_diff and not options.verify_only:
        parser.error("--review-diff requires --verify-only")
    if options.review and not options.task:
        parser.error("Use --review-diff for review in verify-only mode")
    return options


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _verify(unity: Unity, operations: list[str], checks: list[dict]) -> dict:
    for operation in operations:
        print(f"Unity: {operation}", flush=True)
        evidence = unity.execute(operation)
        checks.append(evidence)
        if not evidence["ok"]:
            return evidence
    return checks[-1]


def _execute(args: argparse.Namespace) -> int:
    started = time.monotonic()
    uses_agent = args.task is not None or args.review_diff is not None
    if uses_agent and args.backend == "api" and not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Set OPENAI_API_KEY before starting a run.")
    source = args.project.resolve()
    editor = args.unity.resolve()
    if not editor.is_file() or not os.access(editor, os.X_OK):
        raise ValueError("--unity must point to an executable Unity Editor.")
    workspace = create_workspace(source, args.runs.resolve())
    (workspace.root / "baseline.txt").write_text(workspace.base_tree + "\n", encoding="utf-8")
    print(f"Run directory: {workspace.root}", flush=True)

    report = {"task": args.task, "case_id": args.case_id, "model": MODEL if uses_agent and args.backend == "api" else None,
              "backend": args.backend if uses_agent else None,
              "configuration": args.codex_effort if uses_agent and args.backend == "codex" else None,
              "mode": "scenario" if args.scenario else "verify_only" if args.verify_only else "agent",
              "baseline_tree": workspace.base_tree, "status": "incomplete", "attempts": []}
    unity = Unity(workspace, editor, args.target, args.timeout)
    tools = ProjectTools(unity)
    operations = ["compile"]
    operations.extend(["editmode", "playmode"] if args.tests == "both" else [args.tests])
    operations.append("build")

    agent = None
    try:
        if args.scenario:
            evidence = tools.run_gameplay_scenario(args.scenario)
            report["attempts"].append({"checks": [evidence]})
            if evidence.get("results"):
                report["game_state"] = tools.capture_game_state(evidence["results"])
            report["status"] = "passed" if evidence["ok"] else "verification_failed"
            return 0 if evidence["ok"] else 1

        if uses_agent:
            agent = (CodexAgent(workspace, args.codex, args.codex_effort) if args.backend == "codex"
                     else Agent(tools, workspace.artifacts / "trace.jsonl", args.api_budget_usd))
        if args.verify_only:
            checks = []
            report["attempts"].append({"checks": checks})
            evidence = _verify(unity, operations, checks)
            report["status"] = "passed" if evidence["ok"] else "verification_failed"
            if evidence["ok"]:
                report["build"] = evidence["build"]
            if evidence["ok"] and args.review_diff:
                report["review"] = assess(agent, args.review_diff.read_text(encoding="utf-8"), checks)
                if report["review"]["blocked"]:
                    report["status"] = "review_blocked"
                    return 1
            return 0 if evidence["ok"] else 1

        notes = retrieve(workspace.project, args.task)
        report["sources"] = [{"path": note["path"], "line": note["line"]} for note in notes]
        for reference in report["sources"]:
            print(f"Project context: {reference['path']}:{reference['line']}")
        context = {"task": args.task, "retrieved_project_notes": notes}
        planning_prompt = json.dumps(context, ensure_ascii=False)
        if args.parallel_plan:
            print("Planning in parallel: implementation and test design", flush=True)
            plan, quality, overlap = parallel_plan(agent, planning_prompt)
            plan["quality_plan"] = quality
            report["planning"] = {"roles": ["implementation", "test_design"], "overlap_seconds": overlap}
        else:
            plan = json.loads(agent.run(planning_prompt, planning=True))
        report["plan"] = plan
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        approval_started = time.monotonic()
        if args.approval_stdin:
            print("WORKBENCH_APPROVAL_REQUIRED", flush=True)
            approved = sys.stdin.readline().strip().lower() == "y"
        else:
            approved = (sys.stdin.isatty()
                        and input("Apply this plan to the workspace? [y/N] ").strip().lower() == "y")
        report["approval_wait_seconds"] = round(time.monotonic() - approval_started, 3)
        if not approved:
            report["status"] = "declined"
            return 2

        prompt = json.dumps({**context, "approved_plan": plan}, ensure_ascii=False)
        for attempt in range(args.repairs + 1):
            print(f"Implementation attempt {attempt + 1}", flush=True)
            record = {"summary": agent.run(prompt), "checks": []}
            report["attempts"].append(record)
            if not workspace.diff():
                record["checks"].append({"ok": False, "error": "No project changes were made."})
                prompt = json.dumps(
                    {**context, "approved_plan": plan,
                     "instruction": "No project changes were made. Apply the approved implementation."},
                    ensure_ascii=False,
                )
                continue
            evidence = _verify(unity, operations, record["checks"])
            if evidence["ok"]:
                if args.review:
                    record["review"] = assess(agent, workspace.diff(), record["checks"], plan)
                    if record["review"]["blocked"]:
                        prompt = json.dumps({**context, "approved_plan": plan,
                                             "review": record["review"]}, ensure_ascii=False)
                        continue
                report["status"] = "passed"
                report["build"] = evidence["build"]
                return 0

            prompt = json.dumps(
                {**context, "approved_plan": plan, "failed_check": evidence,
                 "instruction": "Inspect the current copy and fix the reported failure."},
                ensure_ascii=False,
            )
        last_attempt = report["attempts"][-1]
        report["status"] = ("review_blocked" if last_attempt.get("review", {}).get("blocked")
                            else "verification_failed")
        return 1
    except (OSError, ValueError, RuntimeError, OpenAIError, subprocess.SubprocessError) as error:
        report["status"] = "error"
        report["error"] = type(error).__name__ if isinstance(error, OpenAIError) else str(error)
        print(report["error"], file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        report["status"] = "interrupted"
        return 130
    finally:
        if isinstance(agent, Agent):
            report["api_usage"] = {"billed_tokens": agent.tokens,
                                   "estimated_cost_usd": round(agent.estimated_cost, 6),
                                   "estimated_budget_usd": agent.budget_usd}
        if isinstance(agent, CodexAgent):
            report["codex_usage"] = agent.usage()
        try:
            diff = workspace.diff()
            (workspace.artifacts / "changes.diff").write_text(diff, encoding="utf-8")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report["diff_error"] = str(error)
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        _write_json(workspace.artifacts / "report.json", report)
        print(f"Report: {workspace.artifacts / 'report.json'}", flush=True)


def main() -> int:
    try:
        return _execute(_parse_args())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
