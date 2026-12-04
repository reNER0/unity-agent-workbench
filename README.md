# Unity Agent Workbench

Unity Agent Workbench is a local CLI for making scoped changes to an existing Unity project. It plans a change, waits for terminal approval, edits a disposable copy and verifies the result in Unity. Each run produces a diff and a report tied to the Editor logs and build.

## Choose a backend

| Mode | Authentication | How it edits |
| --- | --- | --- |
| `--backend codex` | Install Codex CLI and run `codex login` with ChatGPT | Codex plans with read-only access and edits the run copy after approval. |
| `--backend api` | Set `OPENAI_API_KEY` for a funded OpenAI Platform project | GPT-6.2 Sol plans and edits through the Workbench function tools. |

Codex mode uses the CLI's existing sign-in and its applicable usage limits. API mode remains the default for compatibility. Both modes use the same local Unity verification workflow.

## Quick start with Signal Dodge
[Download the macOS demo](https://github.com/reNER0/unity-agent-workbench/releases/tag/v0.1.0). The download includes the verified streak change. The source project in the repository is the baseline you can use to reproduce that change.


**Signal Dodge** is a three-lane 2D arcade game. Use **A/D** or the arrow keys to dodge falling signals. Press **R** or **Space** after a hit to restart. Open [the Unity project](demo/SignalDodge) in Unity Hub with **2022.3.62f2**, then open `Assets/Scenes/Main.unity` and press Play.

Install the Workbench with Python 3.11+ and Git:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Set `UNITY_EDITOR` to the executable from your installed, licensed Unity Editor. For example, on macOS:

```bash
export UNITY_EDITOR=/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity
codex login status

unity-workbench --backend codex \
  --project demo/SignalDodge \
  --unity "$UNITY_EDITOR" \
  --task "Show STREAK x5 after five successful dodges. Add a PlayMode test for the threshold."
```

Use `--backend api` with `OPENAI_API_KEY` set in your environment to run the same task through the Responses API. For your own game, pass its Unity project directory, select an installed build target, and make sure it has Unity Test Framework tests and an enabled build scene.

Approve the displayed plan in the terminal. The command creates a unique run folder under `.workbench/` by default. Keep the output directory outside the source Unity project.

## Browser interface

Start the local UI with:

```bash
unity-workbench-web --unity "$UNITY_EDITOR"
```

Open [the loopback interface](http://127.0.0.1:8765), choose a backend and enter the Unity project path. The browser displays the plan and captures approval before editing. It then displays progress, the report and diff, and offers the successful build as a ZIP. The server listens only on 127.0.0.1 and runs one job at a time. A live Codex browser-service run approved a shield task and produced a [report and downloadable-build verification](evals/evidence/one-hit-shield-web/report.json).

![Workbench browser interface](docs/media/workbench-browser.png)

## Verify Unity without API credits

Use the same command with `--verify-only` in place of `--task`. It snapshots the project, compiles, runs the configured suite, builds and writes the usual report without needing an API key. This mode checks the project's existing behavior without asking the model to change it.

## How it works

```text
CLI → snapshot → read-only plan → terminal approval → patch loop
                                                        ↓
                           diff + report ← Unity compile, tests and build
```

API mode exposes the shared project operations as function tools. The same operations are also available through an MCP stdio entry point. Codex mode lets the CLI edit files in the run workspace and stores its JSONL event stream. Workbench reads Unity's output directly and makes the final status decision.

- `project/` contains the working Unity copy.
- `artifacts/changes.diff` contains changes to Unity source and supported project context.
- `artifacts/report.json` contains the approved plan, attempts and Unity results.
- `artifacts/trace.jsonl` contains API model usage and tool outcomes. Codex writes `codex-*-events.jsonl` and final messages instead.
- The per-operation folders contain Editor logs, test XML or the successful build.

The default verification runs compilation, PlayMode tests and a build in that order. Use `--tests editmode` or `--tests both` to change the suite. A build requires a Unity success receipt and an output artifact. The test gate requires a readable Unity Test Framework report and at least one passing test. Review the diff and test coverage before accepting the change.

## MCP

Start the server from an MCP client using this command and the same Unity executable and target:

```bash
unity-workbench-mcp --run-dir /path/to/run-directory --unity /path/to/Unity
```

Pass a Workbench run folder with a snapshot and artifact directory. The server provides file listing, content search, file reads, Git patch application, Editor operations and log retrieval. Use one client at a time per run folder. Call `run_gameplay_scenario` with an exact PlayMode test name, then pass the returned XML path to `capture_game_state` to read snapshots emitted by the test. The snapshots come from Unity execution evidence.

The same check is available without a model from the CLI:

```bash
unity-workbench --project demo/SignalDodge --unity "$UNITY_EDITOR" \
  --scenario SignalDodge.Tests.GameRoundTests.CrossingSignalsScoreHitAndReset
```

## Review and project references

Workbench retrieves relevant excerpts from the project's `docs/`, README and AGENTS file. The plan prompt receives the excerpts, and the report lists their file paths and starting lines.

In Codex mode, add `--parallel-plan` to run a read-only implementation planner and a separate test planner at the same time. Both finish before approval. The confirmed plan includes test cases and manual checks, and the report records the measured overlap. The browser has the same option.

Add `--review` to an agent run for a separate, read-only review of the patch and Unity results. Critical findings block success and can trigger the configured repair cycle. The reviewer also records criteria that still need manual verification, such as HUD readability.

## Evaluation and CI

The [Signal Dodge evaluation cases](evals/signal-dodge.json) define fixed prompts and criteria. Run each comparison from the same commit, with the same case ID, repair count, Unity version and test mode. Use `--case-id` to group results, then run:

```bash
unity-workbench-evaluate .workbench/run-*/artifacts/report.json
```

To compare Codex settings on the same task and game baseline, run the streak benchmark with `--effort low` and `--effort medium`. The held-out Unity test is added to the run copy after the agent edits, then removed from the exported diff.

```bash
python evals/run_streak_contract.py --effort low --unity "$UNITY_EDITOR" --runs .workbench/benchmark
python evals/run_streak_contract.py --effort medium --unity "$UNITY_EDITOR" --runs .workbench/benchmark
```

[Measured runs](evals/evidence/README.md#codex-reasoning-comparison) include Unity results, time excluding approval and token usage for both settings.

The summary reports successful builds, completed runs, repair attempts, elapsed time when recorded, review findings and estimated API cost where available. API estimates use GPT-6.2 Sol Standard token rates. Codex subscription usage and API billing are tracked separately. Model review findings are not ground-truth gameplay measurements.

The GitHub workflow runs Python checks on pushes and pull requests. A manual main-branch job runs Unity on a licensed self-hosted macOS runner labelled `unity`, using the repository variable `UNITY_EDITOR`. Without a review base this makes no model calls. Supplying a base commit enables read-only review of the demo diff. Choose `codex` to use the runner's ChatGPT sign-in, or set `CODEX_CLI` to its executable if it is outside PATH. Choosing `api` instead requires the repository secret `OPENAI_API_KEY`. With a dedicated trusted runner, the `UNITY_PR_CI=true` repository variable also enables Unity and Codex checks for non-draft same-repository PRs targeting main. Fork PRs use hosted Python checks. A critical finding fails the job. This was verified on the [restart cleanup pull request](https://github.com/reNER0/unity-agent-workbench/pull/1). [The PR run](https://github.com/reNER0/unity-agent-workbench/actions/runs/47342477536) compiled Unity, passed five PlayMode tests, built the player and saved a Codex review without an API key.

## Recorded benchmark runs

The [published evidence](evals/evidence) contains two real Codex runs, starting from the same pre-integration-test version of the demo, plus a separate test of the latest baseline. In the controlled recovery run a temporary fixture deliberately introduced a compiler error after the first edit. Unity returned CS1525. Codex removed the fault in the second attempt; compilation, three PlayMode tests, build and read-only review passed. The [31-second replay](https://github.com/reNER0/unity-agent-workbench/releases/download/v0.1.0/Signal-Dodge-workbench-replay.mp4) uses the real run result and two scripted HUD captures. It is not a continuous screen recording.

![Signal Dodge shows STREAK x5 at score five](docs/media/signal-dodge-streak.png)

`--api-budget-usd` stops additional API requests after the available usage reaches the estimate, with a default of $2. A request already in flight can exceed that threshold. Direct API runs, cost comparisons across models and independent scoring of all game criteria are pending.

## Verification status

- A live Codex run signed in with ChatGPT, planned the milestone, waited for approval, changed the score state and HUD, and added a threshold test. Unity passed all three PlayMode tests and built a macOS app (Apple silicon and Intel). The packaged app was smoke-tested in a headless launch on Apple silicon. The release includes the generated source patch.

- A temporary Unity project passed script compilation and one PlayMode test, then produced a macOS application that initialized the Unity engine in a headless launch.
- A deliberately failing PlayMode assertion produced exit status 1, named the failing test in the report, and skipped the build.
- A local MCP client connected over stdio, searched project contents and applied a patch to a workspace copy. The resulting diff contained the change and the source project was untouched.
- The full API adapter flow was exercised with an in-process HTTP transport. It read project files, returned a plan, accepted approval, applied the release patch, ran real Unity checks and generated a review request for the completed build. [The report](evals/evidence/offline-api-contract/report.json) records five PlayMode tests and zero live API calls. Live model behavior and billing are outside this check.

## Scope

The initial workflow targets self-contained Unity projects. Project symlinks are rejected. External local packages and custom build pipelines may require project-specific changes. The model receives selected project files, diagnostics and the task through the API. Workbench creates an isolated copy for file changes. Unity still runs project code with the current user's process permissions, so use projects and changes you trust.

A passing run covers the configured checks. Gameplay beyond those checks, build startup and input handling require separate verification.
