"""Export portable test evidence without raw editor logs or prompts from other projects."""

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--offline-contract", action="store_true",
                        help="Mark a local transport fixture and omit synthetic API usage")
    parser.add_argument("--case-id", help="Label a run captured before case IDs were recorded")
    args = parser.parse_args()
    run = args.run.resolve()
    output = args.output.resolve()
    artifacts = run / "artifacts"
    output.mkdir(parents=True, exist_ok=True)

    def portable(text: str) -> str:
        return text.replace(str(run), "$RUN_DIR").replace(str(Path.home()), "$HOME")

    report = json.loads(portable((artifacts / "report.json").read_text(encoding="utf-8")))
    if args.case_id and not report.get("case_id"):
        report["case_id"] = args.case_id
    if args.offline_contract:
        report["mode"] = "offline_contract"
        report["live_openai_requests"] = 0
        report.pop("api_usage", None)
    (output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    for path in sorted(artifacts.glob("*/results.xml")):
        (output / f"{path.parent.name}-results.xml").write_text(
            portable(path.read_text(encoding="utf-8")), encoding="utf-8",
        )

    turns = []
    for path in sorted(artifacts.glob("codex-*-events.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if event.get("type") == "turn.completed" and "usage" in event:
                turns.append({"trace": path.name, "usage": event["usage"]})
    if turns:
        (output / "codex-usage.json").write_text(json.dumps(turns, indent=2) + "\n",
                                                encoding="utf-8")


if __name__ == "__main__":
    main()
