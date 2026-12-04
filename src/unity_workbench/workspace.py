"""Isolated project copies and change tracking."""

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp

PROJECT_DIRS = {"Assets", "Packages", "ProjectSettings"}
PROJECT_CONTEXT = {"README.md", "AGENTS.md", "docs"}
EXCLUDED = {".git", ".env", ".workbench", ".DS_Store", "Library", "Temp",
            "Logs", "Obj", "obj", "UserSettings", "Build", "Builds"}


@dataclass(frozen=True)
class Workspace:
    root: Path
    base_tree: str

    @property
    def project(self) -> Path:
        return self.root / "project"

    @property
    def artifacts(self) -> Path:
        return self.root / "artifacts"

    def git(self, *args: str, patch: str | None = None) -> str:
        result = subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "-C", str(self.project), *args],
            input=patch, capture_output=True, text=True, timeout=120,
        )
        if result.returncode:
            raise ValueError(result.stderr.strip() or "Git command failed")
        return result.stdout

    def diff(self) -> str:
        self.git("add", "-Af", "--", *self.tracked())
        return self.git("diff", "--cached", "--binary", "--no-ext-diff",
                        "--no-textconv", self.base_tree, "--")

    def tracked(self) -> list[str]:
        return sorted(
            name for name in PROJECT_DIRS | PROJECT_CONTEXT
            if (self.project / name).exists() or name in PROJECT_DIRS
        )


def validate_project(path: Path) -> None:
    for name in PROJECT_DIRS:
        if not (path / name).is_dir():
            raise ValueError(f"Unity project is missing {name}/")
    for path_in_project in ("ProjectSettings/ProjectVersion.txt", "Packages/manifest.json"):
        if not (path / path_in_project).is_file():
            raise ValueError(f"Unity project is missing {path_in_project}")


def create_workspace(source: Path, runs: Path) -> Workspace:
    source = source.resolve()
    runs = runs.resolve()
    validate_project(source)
    if runs.is_relative_to(source):
        raise ValueError("Choose a run directory outside the source Unity project.")
    runs.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="run-", dir=runs))
    workspace = Workspace(root, "")
    workspace.project.mkdir()
    workspace.artifacts.mkdir()

    def excluded(folder: str, names: list[str]) -> set[str]:
        ignored = {name for name in names if name in EXCLUDED or name.startswith(".env.")}
        for name in set(names) - ignored:
            if (Path(folder) / name).is_symlink():
                raise ValueError(f"Symlinks are unsupported in project snapshots: {name}")
        return ignored

    for item in source.iterdir():
        if item.name not in PROJECT_DIRS | PROJECT_CONTEXT:
            continue
        if item.name in excluded(str(source), [item.name]):
            continue
        target = workspace.project / item.name
        if item.is_dir():
            shutil.copytree(item, target, ignore=excluded)
        elif item.is_file():
            shutil.copy2(item, target)

    workspace.git("init", "--quiet", "--template=")
    workspace.git("add", "-f", "--", *workspace.tracked())
    return Workspace(root, workspace.git("write-tree").strip())
