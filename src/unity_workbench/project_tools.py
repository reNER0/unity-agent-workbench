"""Shared Unity project operations for the CLI and the MCP server."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .unity import Unity

READ_ROOTS = {"Assets", "Packages", "ProjectSettings", "docs"}
READ_FILES = {"README.md", "AGENTS.md"}
TEXT_EXTENSIONS = {".cs", ".json", ".asmdef", ".asmref", ".md", ".txt",
                   ".unity", ".prefab", ".asset", ".meta", ".shader", ".uxml", ".uss"}
WRITABLE_ROOTS = {"Assets", "ProjectSettings"}


class ProjectTools:
    def __init__(self, unity: Unity):
        self.unity = unity
        self.workspace = unity.workspace

    def _project_path(self, name: str) -> Path:
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError("Provide a relative path inside the Unity project.")
        if any(part.startswith(".") for part in relative.parts):
            raise ValueError("Hidden paths are excluded.")
        if relative.parts[0] not in READ_ROOTS and name not in READ_FILES:
            raise ValueError("Path is outside the accessible project roots.")
        path = self.workspace.project / relative
        if not path.resolve().is_relative_to(self.workspace.project):
            raise ValueError("Path resolves outside the project.")
        return path

    def _text_files(self):
        root = self.workspace.project
        for scope in sorted(READ_ROOTS | READ_FILES):
            entry = root / scope
            candidates = entry.rglob("*") if entry.is_dir() else [entry]
            for path in candidates:
                relative = path.relative_to(root)
                if (path.is_file() and path.suffix.lower() in TEXT_EXTENSIONS
                        and not any(part.startswith(".") for part in relative.parts)
                        and path.resolve().is_relative_to(root)):
                    yield relative.as_posix(), path

    def list_files(self, query: str = "") -> list[str]:
        """List accessible text assets whose path contains the query."""
        matches = []
        needle = query.casefold()
        for name, _ in self._text_files():
            if needle in name.casefold():
                matches.append(name)
                if len(matches) == 200:
                    break
        return matches

    def search_files(self, query: str, path_query: str = "") -> list[dict]:
        """Find a literal string in project text and return file names and line numbers."""
        needle = query.strip().casefold()
        if not needle or len(needle) > 256:
            raise ValueError("Provide a search term of 1 to 256 characters.")
        path_filter = path_query.casefold()
        matches = []
        remaining_bytes = 16_000_000
        for name, path in self._text_files():
            if path_filter not in name.casefold():
                continue
            size = path.stat().st_size
            if size > 1_000_000:
                continue
            if size > remaining_bytes:
                break
            remaining_bytes -= size
            with path.open(encoding="utf-8", errors="replace") as stream:
                for number, line in enumerate(stream, start=1):
                    column = line.casefold().find(needle)
                    if column >= 0:
                        start = max(0, column - 80)
                        matches.append({"path": name, "line": number,
                                        "text": line[start:start + 240].strip()})
                        if len(matches) == 40:
                            return matches
        return matches

    def read_file(self, path: str, start_line: int = 1) -> dict:
        """Read a window of up to 200 lines from a project text asset."""
        candidate = self._project_path(path)
        if start_line < 1:
            raise ValueError("start_line must be at least one.")
        if candidate.suffix.lower() not in TEXT_EXTENSIONS or not candidate.is_file():
            raise ValueError("Expected a supported text file.")
        if candidate.stat().st_size > 2_000_000:
            raise ValueError("File exceeds the 2 MB read limit.")
        lines = candidate.read_text(encoding="utf-8").splitlines()
        return {"path": path, "start_line": start_line, "total_lines": len(lines),
                "text": "\n".join(lines[start_line - 1:start_line + 199])[:24000]}

    def apply_patch(self, patch: str) -> dict:
        """Apply a unified Git patch to text assets in the working copy."""
        if len(patch) > 160000:
            raise ValueError("Patch exceeds the size limit.")
        unsupported_headers = ("rename from ", "copy from ", "old mode ", "new mode ",
                               "GIT binary patch")
        for line in patch.splitlines():
            if line.startswith(unsupported_headers):
                raise ValueError("Use a text patch without renames, copies or mode changes.")
            if line.startswith(("new file mode ", "deleted file mode ")) and not line.endswith(" 100644"):
                raise ValueError("Only regular, non-executable files may be added or deleted.")
        stats = self.workspace.git("apply", "--numstat", "-z", "-", patch=patch)
        entries = stats.rstrip("\0").split("\0") if stats else []
        if not entries:
            raise ValueError("Patch contains no file changes.")
        for entry in entries:
            added, removed, name = entry.split("\t", 2)
            path = self._project_path(name)
            if (not added.isdecimal() or not removed.isdecimal()
                    or Path(name).parts[0] not in WRITABLE_ROOTS
                    or path.suffix.lower() not in TEXT_EXTENSIONS):
                raise ValueError(f"Unsupported patch path: {name}")
        self.workspace.git("apply", "--check", "-", patch=patch)
        self.workspace.git("apply", "-", patch=patch)
        return {"ok": True, "files": len(entries)}

    def run_unity(self, operation: str) -> dict:
        """Run compile, editmode, playmode or build and return the evidence paths."""
        return self.unity.execute(operation)

    def run_gameplay_scenario(self, scenario: str) -> dict[str, Any]:
        """Run one fully qualified Unity PlayMode test and return its evidence paths."""
        return self.unity.execute("playmode", scenario=scenario)

    def capture_game_state(self, results: str) -> list[dict[str, Any]]:
        """Read structured state snapshots emitted by tests in this run's Unity XML."""
        candidate = Path(results).resolve()
        if (not candidate.is_relative_to(self.workspace.artifacts)
                or candidate.name != "results.xml" or not candidate.is_file()
                or candidate.stat().st_size > 5_000_000):
            raise ValueError("Expected a bounded Unity results.xml from this run.")
        snapshots = []
        prefix = "WORKBENCH_STATE "
        try:
            root = ET.parse(candidate).getroot()
        except ET.ParseError as error:
            raise ValueError("Unity results.xml is invalid.") from error
        for case in root.iter("test-case"):
            for line in (case.findtext("output") or "").splitlines():
                line = line.strip()
                if not line.startswith(prefix) or len(line) > 4000:
                    continue
                try:
                    state = json.loads(line[len(prefix):])
                except json.JSONDecodeError:
                    continue
                if isinstance(state, dict):
                    snapshots.append({"test": case.get("fullname"), "state": state})
                    if len(snapshots) == 40:
                        return snapshots
        return snapshots

    def read_log(self, path: str) -> str:
        """Read the last 16 KB of a log from this run."""
        candidate = Path(path).resolve()
        if not candidate.is_relative_to(self.workspace.artifacts) or candidate.suffix != ".log":
            raise ValueError("Expected a log from the current run artifacts.")
        with candidate.open("rb") as stream:
            stream.seek(max(0, candidate.stat().st_size - 16000))
            return stream.read(16000).decode("utf-8", errors="replace")
