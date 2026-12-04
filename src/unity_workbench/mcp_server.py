"""Expose the Unity workspace tools over MCP stdio."""

import argparse
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .project_tools import ProjectTools
from .unity import BUILD_TARGETS, Unity
from .workspace import Workspace, validate_project


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--unity", type=Path, required=True)
    parser.add_argument("--target", choices=BUILD_TARGETS, default="StandaloneOSX")
    parser.add_argument("--timeout", type=int, default=600)
    config = parser.parse_args()
    workspace = Workspace(config.run_dir.resolve(), "")
    validate_project(workspace.project)
    if not (workspace.root / "baseline.txt").is_file() or not workspace.artifacts.is_dir():
        parser.error("--run-dir must reference a Workbench run.")
    tools = ProjectTools(Unity(workspace, config.unity.resolve(), config.target, config.timeout))
    server = FastMCP("Unity Workbench")
    for tool in (tools.list_files, tools.search_files, tools.read_file, tools.apply_patch,
                 tools.run_unity, tools.run_gameplay_scenario, tools.capture_game_state,
                 tools.read_log):
        server.add_tool(tool)
    server.run(transport="stdio")
