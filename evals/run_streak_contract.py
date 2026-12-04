"""Run a fixed Codex benchmark with an evaluator-owned Unity test."""

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from unity_workbench import cli

ROOT = Path(__file__).resolve().parent
TASK = (
    "Show STREAK x5 on the Signal Dodge HUD after five successful dodges. "
    "Expose a public read-only bool property named HasFiveDodgeStreak on PilotState. "
    "It must be false after four dodges, true after five, stay true after a fatal hit, "
    "and be false on restart. Preserve existing scoring and collision behavior. "
    "Add a focused PlayMode test for the milestone threshold."
)
ORACLE_TEST = "SignalDodge.Tests.StreakContractTests.LiveCrossingsUnlockStreakAtFiveAndRestartClearsIt"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effort", choices=("low", "medium", "high"), required=True)
    parser.add_argument("--unity", required=True, type=Path)
    parser.add_argument("--runs", required=True, type=Path)
    args = parser.parse_args()
    verify = cli._verify

    def verify_with_oracle(unity, operations, checks):
        destination = unity.workspace.project / "Assets/Tests/PlayMode/StreakContractTests.cs"
        meta = destination.with_suffix(".cs.meta")
        if destination.exists() or meta.exists():
            raise ValueError("The evaluator's test paths must be absent before verification.")
        oracle = ROOT / "oracles/StreakContractTests.cs"
        try:
            destination.write_bytes(oracle.read_bytes())
            meta.write_text("fileFormatVersion: 2\nguid: d1a8ced50bb940e0a65e732739dd9d7d\n",
                            encoding="utf-8")
            evidence = verify(unity, operations, checks)
            for check in checks:
                if check["operation"] == "playmode" and check.get("results"):
                    test = next((case for case in ET.parse(check["results"]).iter("test-case")
                                 if case.get("fullname") == ORACLE_TEST), None)
                    check["independent_check"] = {
                        "test": ORACLE_TEST,
                        "result": test.get("result") if test is not None else "Missing",
                    }
                    if check["independent_check"]["result"] != "Passed":
                        check.update(ok=False, error="The independent streak test did not pass.")
                        return check
            return evidence
        finally:
            destination.unlink(missing_ok=True)
            meta.unlink(missing_ok=True)

    original_arguments = sys.argv
    try:
        cli._verify = verify_with_oracle
        sys.argv = [original_arguments[0], "--backend", "codex", "--codex-effort", args.effort,
                    "--review", "--repairs", "1", "--case-id", "streak-contract",
                    "--project", str(ROOT.parent / "demo/SignalDodge"),
                    "--unity", str(args.unity.resolve()), "--runs", str(args.runs.resolve()),
                    "--task", TASK]
        return cli.main()
    finally:
        sys.argv = original_arguments
        cli._verify = verify


if __name__ == "__main__":
    raise SystemExit(main())
