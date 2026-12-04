# Unity Agent Workbench

Unity Agent Workbench is a local CLI for making scoped changes to an existing Unity project. It asks GPT‑6.2 Sol for a plan, waits for approval, edits a disposable copy, then runs the Editor and records the outcome. The handoff includes a diff and evidence from Unity.

**Status:** local Unity verification passed on macOS with Unity 2022.3.62f2. A live OpenAI agent run is pending.

## Requirements

- Python 3.11 or newer and Git
- An installed and licensed Unity Editor matching the project version, with the chosen build target installed
- An existing Unity project with Unity Test Framework, tests for the selected mode and at least one enabled build scene
- An OpenAI Platform API key with access to `gpt-6.2-sol`

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Set `OPENAI_API_KEY` in your shell environment before running the CLI. The example below uses an installed macOS Editor and a standalone macOS build. Substitute your project, installed version and task.

```bash
unity-workbench \
  --project /path/to/UnityProject \
  --unity /Applications/Unity/Hub/Editor/6000.0.0f1/Unity.app/Contents/MacOS/Unity \
  --task "Make the first hit consume the shield and the second deal damage" \
  --target StandaloneOSX \
  --tests playmode
```

The plan appears in the terminal for approval. The command creates a unique run folder under `.workbench/` by default. Keep the output directory outside the source Unity project.

## Verify Unity without API credits

Use the same command with `--verify-only` in place of `--task`. It snapshots the project, compiles, runs the configured suite, builds and writes the usual report without needing an API key. This mode checks the project's existing behavior without asking the model to change it.

## How it works

```text
CLI → snapshot → read-only plan → terminal approval → patch loop
                                                        ↓
                           diff + report ← Unity compile, tests and build
```

The CLI uses the OpenAI Responses API with local function tools. The same project operations are available through a separate MCP stdio entry point. The orchestration code reads Unity's output directly and makes the final status decision.

- `project/` contains the working Unity copy.
- `artifacts/changes.diff` contains changes to Unity source and supported project context.
- `artifacts/report.json` contains the approved plan, attempts and Unity results.
- `artifacts/trace.jsonl` contains model usage and tool outcomes.
- The per-operation folders contain Editor logs, test XML or the successful build.

The default verification runs compilation, PlayMode tests and a build in that order. Use `--tests editmode` or `--tests both` to change the suite. A build requires a Unity success receipt and an output artifact. The test gate requires a readable Unity Test Framework report and at least one passing test. Review the diff and test coverage before accepting the change.

## MCP

Start the server from an MCP client using this command and the same Unity executable and target:

```bash
unity-workbench-mcp --run-dir /path/to/run-directory --unity /path/to/Unity
```

Pass a Workbench run folder with a snapshot and artifact directory. The server provides file listing, content search, file reads, Git patch application, Editor operations and log retrieval. Use one client at a time per run folder.

## Verification status

- A temporary Unity project passed script compilation and one PlayMode test, then produced a macOS application that initialized the Unity engine in a headless launch.
- A deliberately failing PlayMode assertion produced exit status 1, named the failing test in the report, and skipped the build.
- A local MCP client connected over stdio, searched project contents and applied a patch to a workspace copy. The resulting diff contained the change and the source project was untouched.
- The OpenAI SDK request, local tool execution and subsequent tool-result request passed against an in-process HTTP transport. Live model output, authentication, and actual API usage remain unverified.

## Scope

The initial workflow targets self-contained Unity projects. Project symlinks are rejected. External local packages and custom build pipelines may require project-specific changes. The model receives selected project files, diagnostics and the task through the API. Workbench creates an isolated copy for file changes. Unity still runs project code with the current user's process permissions, so use projects and changes you trust.

A passing run covers the configured checks. Gameplay beyond those checks, build startup and input handling require separate verification.
