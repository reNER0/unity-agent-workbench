"""A loopback-only browser interface for the Workbench CLI."""

import argparse
import json
import secrets
import shutil
import subprocess
import sys
import threading
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .unity import BUILD_TARGETS


class LocalRun:
    def __init__(self, base: Path, editor: Path):
        self.base = base
        self.editor = editor
        self.lock = threading.Lock()
        self.process = None
        self.logs = deque(maxlen=400)
        self.directory = None
        self.state = "idle"

    def start(self, options: dict) -> None:
        project = str(options.get("project", "")).strip()
        backend = options.get("backend", "codex")
        target = options.get("target", "StandaloneOSX")
        task = str(options.get("task", "")).strip()
        if not project or backend not in ("codex", "api", "verify_only") or target not in BUILD_TARGETS:
            raise ValueError("Select a Unity project, backend and build target.")
        if backend != "verify_only" and not task:
            raise ValueError("Enter a task before starting an agent.")
        args = [sys.executable, "-u", "-m", "unity_workbench.cli",
                "--project", project, "--unity", str(self.editor), "--target", target,
                "--runs", str(self.base)]
        if backend == "verify_only":
            args.append("--verify-only")
        else:
            args += ["--backend", backend, "--task", task, "--approval-stdin"]
            if options.get("review") is True:
                args.append("--review")
            if backend == "codex" and options.get("parallel_plan") is True:
                args.append("--parallel-plan")
        with self.lock:
            if self.process is not None:
                raise ValueError("Wait for the current run to finish.")
            process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.logs.clear()
            self.directory = None
            self.state = "running"
            self.process = process
            threading.Thread(target=self._read, args=(process,), daemon=True).start()

    def _read(self, process) -> None:
        with process.stdout as stdout:
            for line in stdout:
                message = line.rstrip()
                with self.lock:
                    if message == "WORKBENCH_APPROVAL_REQUIRED":
                        self.state = "approval"
                    elif message.startswith("Run directory: "):
                        directory = Path(message.removeprefix("Run directory: ")).resolve()
                        if directory.parent == self.base:
                            self.directory = directory
                    self.logs.append(message)
        process.wait()
        with self.lock:
            process.stdin.close()
            self.process = None
            self.state = "finished" if process.returncode == 0 else "declined" if process.returncode == 2 else "failed"

    def confirm(self, approved: bool) -> None:
        with self.lock:
            if self.state != "approval" or self.process is None:
                raise ValueError("There is no plan waiting for approval.")
            self.process.stdin.write("y\n" if approved else "n\n")
            self.process.stdin.flush()
            self.state = "running"

    def _artifact(self, name: str) -> Path | None:
        if self.directory is None:
            return None
        file = self.directory / "artifacts" / name
        return file if file.is_file() else None

    def snapshot(self) -> dict:
        with self.lock:
            result = {"state": self.state, "logs": list(self.logs)}
            if self.process is not None:
                return result
            if report := self._artifact("report.json"):
                result["report"] = json.loads(report.read_text(encoding="utf-8"))
            if diff := self._artifact("changes.diff"):
                with diff.open(encoding="utf-8") as file:
                    result["diff"] = file.read(48000)
            return result

    def archive(self) -> Path:
        with self.lock:
            report = self._artifact("report.json")
            if self.state != "finished" or not report:
                raise ValueError("A successful Unity build is required.")
            build = json.loads(report.read_text(encoding="utf-8")).get("build")
            if not build:
                raise ValueError("No build was recorded.")
            player = Path(build).resolve()
            artifacts = report.parent.resolve()
            if not player.is_relative_to(artifacts) or not player.exists():
                raise ValueError("Build path is outside the run artifacts.")
            archive = artifacts / "player.zip"
            if archive.is_file():
                return archive
            if sys.platform == "darwin" and player.suffix == ".app":
                subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                                str(player), str(archive)], check=True, timeout=60)
            else:
                folder = player if player.is_dir() else player.parent
                shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=folder)
            return archive


def handler_for(run: LocalRun, token: str):
    class Handler(BaseHTTPRequestHandler):
        def _bytes(self, body: bytes, kind: str, status: int = HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, value: dict, status: int = HTTPStatus.OK) -> None:
            self._bytes(json.dumps(value).encode(), "application/json", status)

        def _host_allowed(self) -> bool:
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self) -> None:
            if not self._host_allowed():
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            try:
                if self.path == "/":
                    html = Path(__file__).with_name("workbench.html").read_text(encoding="utf-8")
                    self._bytes(html.replace("__WORKBENCH_TOKEN__", token).encode(), "text/html; charset=utf-8")
                elif self.path == "/state":
                    self._json(run.snapshot())
                elif self.path == "/build.zip":
                    archive = run.archive()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", 'attachment; filename="unity-player.zip"')
                    self.send_header("Content-Length", str(archive.stat().st_size))
                    self.end_headers()
                    with archive.open("rb") as file:
                        shutil.copyfileobj(file, self.wfile)
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:
            if not self._host_allowed() or not secrets.compare_digest(
                    self.headers.get("X-Workbench-Token", ""), token):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= 32000:
                    raise ValueError("Request body must be between 1 and 32,000 bytes.")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("Expected a JSON object.")
                if self.path == "/start":
                    run.start(request)
                elif self.path == "/approval":
                    run.confirm(request.get("approved") is True)
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                self._json({"ok": True})
            except (KeyError, OSError, TypeError, ValueError) as error:
                self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)

        def log_message(self, _format, *_args):
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unity", required=True, type=Path)
    parser.add_argument("--runs", default=Path(".workbench"), type=Path)
    parser.add_argument("--port", default=8765, type=int)
    args = parser.parse_args()
    run = LocalRun(args.runs.resolve(), args.unity.resolve())
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(run, secrets.token_hex(32))) as server:
        print(f"Workbench UI: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            with run.lock:
                if run.process:
                    run.process.terminate()
