"""Run predefined Unity Editor operations and retain their evidence."""

import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from uuid import uuid4

from .workspace import Workspace

BUILD_TARGETS = {
    "StandaloneOSX": ("osxuniversal", "Game.app"),
    "StandaloneWindows64": ("win64", "Game.exe"),
    "StandaloneLinux64": ("linux64", "Game.x86_64"),
    "WebGL": ("webgl", "WebGL"),
}
TEST_MODES = {"editmode": "EditMode", "playmode": "PlayMode"}
COMPILER_ERROR = re.compile(r"\berror CS[0-9]+:|Scripts have compiler errors", re.IGNORECASE)


class Unity:
    def __init__(self, workspace: Workspace, editor: Path, target: str, timeout: int):
        self.workspace = workspace
        self.editor = editor
        self.target = target
        self.timeout = timeout

    def execute(self, operation: str, *, scenario: str | None = None) -> dict:
        if scenario is not None and (operation != "playmode" or not re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){1,15}", scenario
        ) or len(scenario) > 200):
            raise ValueError("Provide the fully qualified name of a PlayMode test.")
        if operation not in {"compile", "editmode", "playmode", "build"}:
            raise ValueError(f"Unknown Unity operation: {operation}")

        folder = self.workspace.artifacts / (operation + "-" + uuid4().hex[:8])
        folder.mkdir()
        log = folder / "Editor.log"
        results = folder / "results.xml"
        target_argument, build_name = BUILD_TARGETS[self.target]
        build = folder / build_name
        receipt = folder / "build.ok"
        args = [str(self.editor), "-batchmode", "-projectPath", str(self.workspace.project),
                "-buildTarget", target_argument, "-logFile", str(log)]
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("OPENAI_")}
        helper = None

        if operation in TEST_MODES:
            args += ["-runTests", "-testPlatform", TEST_MODES[operation],
                     "-testResults", str(results)]
            if scenario is not None:
                args += ["-testFilter", f"^{re.escape(scenario)}$"]
        elif operation == "build":
            helper = self.workspace.project / "Assets" / ("WorkbenchBuild_" + uuid4().hex)
            (helper / "Editor").mkdir(parents=True)
            helper_source = Path(__file__).with_name("BuildEntryPoint.cs")
            (helper / "Editor" / helper_source.name).write_bytes(helper_source.read_bytes())
            env.update(WORKBENCH_BUILD_PATH=str(build), WORKBENCH_BUILD_RECEIPT=str(receipt))
            args += ["-quit", "-executeMethod", "WorkbenchTools.BuildEntryPoint.Build"]
        else:
            args += ["-quit"]

        status = {"ok": False, "operation": operation, "log": str(log)}
        if scenario is not None:
            status["scenario"] = scenario
        try:
            with (folder / "process.log").open("wb") as stream:
                process = subprocess.run(
                    args, cwd=self.workspace.project, env=env, stdin=subprocess.DEVNULL,
                    stdout=stream, stderr=subprocess.STDOUT, timeout=self.timeout,
                )
            status["exit_code"] = process.returncode
            status["ok"] = process.returncode == 0
            if operation in TEST_MODES:
                self._record_tests(results, status)
            elif operation == "compile":
                with log.open(encoding="utf-8", errors="replace") as editor_log:
                    compiler_error = next((line.strip() for line in editor_log
                                           if COMPILER_ERROR.search(line)), None)
                if compiler_error:
                    status.update(ok=False, error=compiler_error)
            elif operation == "build":
                status["ok"] = status["ok"] and receipt.is_file() and build.exists()
                if status["ok"]:
                    status["build"] = str(build)
                else:
                    status["error"] = "Build did not produce a verified artifact."
        except (OSError, subprocess.TimeoutExpired) as error:
            status.update(ok=False, error=str(error))
        finally:
            if helper:
                shutil.rmtree(helper)
                helper.with_suffix(".meta").unlink(missing_ok=True)
        (folder / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
        return status

    @staticmethod
    def _record_tests(results: Path, status: dict) -> None:
        try:
            run = ET.parse(results).getroot()
            passed = int(run.attrib.get("passed", 0))
            failed = int(run.attrib.get("failed", 0))
        except (OSError, ET.ParseError, ValueError):
            status.update(ok=False, error="No readable Unity Test Framework report.")
            return
        status.update(results=str(results), passed=passed, failed=failed,
                      ok=status["ok"] and run.get("result") == "Passed"
                      and passed > 0 and failed == 0)
        if scenario := status.get("scenario"):
            cases = [case for case in run.iter("test-case") if case.get("fullname") == scenario]
            if len(cases) != 1 or cases[0].get("result") != "Passed":
                status.update(ok=False, error="The requested scenario did not pass exactly once.")
                return
        if not status["ok"]:
            failures = [case.get("fullname") or case.get("name")
                        for case in run.iter("test-case") if case.get("result") == "Failed"]
            status["failed_tests"] = failures[:20]
            status["error"] = "The selected Unity test run did not pass."
