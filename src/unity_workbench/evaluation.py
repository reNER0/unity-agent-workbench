"""Summarize measured outcomes from existing Workbench run reports."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


def summarize(paths: list[Path]) -> dict:
    groups = defaultdict(list)
    for path in paths:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("mode") != "agent":
            continue
        key = (report.get("case_id") or "unlabelled", report.get("backend") or "unknown",
               report.get("configuration") or "default")
        groups[key].append(report)

    results = []
    for (case, backend, configuration), runs in sorted(groups.items()):
        passed = sum(run["status"] == "passed" for run in runs)
        builds = sum(any(check.get("ok") and check["operation"] == "build"
                         for attempt in run.get("attempts", [])
                         for check in attempt.get("checks", []))
                     for run in runs)
        seconds = [run["elapsed_seconds"] for run in runs if "elapsed_seconds" in run]
        active_seconds = [max(0, run["elapsed_seconds"] - run["approval_wait_seconds"])
                          for run in runs if "elapsed_seconds" in run and "approval_wait_seconds" in run]
        independent = [check["independent_check"] for run in runs
                       for attempt in run.get("attempts", []) for check in attempt.get("checks", [])
                       if "independent_check" in check]
        baselines = sorted({run["baseline_tree"] for run in runs if run.get("baseline_tree")})
        costs = [run["api_usage"]["estimated_cost_usd"] for run in runs if "api_usage" in run]
        reports = [attempt["review"] for run in runs for attempt in run.get("attempts", [])
                   if "review" in attempt]
        full_cost_data = len(costs) == len(runs)
        codex_usage = [run["codex_usage"] for run in runs
                       if run.get("codex_usage", {}).get("reported_turns", 0)]
        results.append({
            "case": case, "backend": backend, "configuration": configuration,
            "runs": len(runs), "passed_runs": passed,
            "successful_builds": builds,
            "repair_attempts": sum(max(0, len(run.get("attempts", [])) - 1) for run in runs),
            "baseline_trees": baselines,
            "median_elapsed_seconds": median(seconds) if seconds else None,
            "median_seconds_excluding_approval": (
                round(median(active_seconds), 3) if active_seconds else None
            ),
            "independent_checks_attempted": len(independent),
            "independent_checks_passed": sum(check["result"] == "Passed" for check in independent),
            "estimated_total_api_cost_usd": round(sum(costs), 6) if full_cost_data else None,
            "estimated_api_cost_per_success_usd": (
                round(sum(costs) / passed, 6) if full_cost_data and passed else None
            ),
            "codex_runs_with_usage": len(codex_usage),
            "median_codex_input_tokens": (median(item["input_tokens"] for item in codex_usage)
                                         if codex_usage else None),
            "median_codex_output_tokens": (median(item["output_tokens"] for item in codex_usage)
                                          if codex_usage else None),
            "reviewed_attempts": len(reports),
            "review_findings": sum(len(review["findings"]) for review in reports),
            "review_unverified_items": sum(len(review["unverified"]) for review in reports),
        })
    return {"results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.reports), indent=2))
    return 0
