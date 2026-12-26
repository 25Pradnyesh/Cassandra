import argparse
import os
from functools import partial
from pathlib import Path

from anyio import to_thread

from . import _process, tools

try:
    from mcp.server.mcpserver import MCPServer
except ModuleNotFoundError:
    from mcp.server.fastmcp import FastMCP as MCPServer


def create_server(workspace: str | Path):
    root = tools._root(workspace)
    server = MCPServer("cassandra")

    async def call(tool, *args):
        return await to_thread.run_sync(partial(tool, *args, workspace=root))

    @server.tool(description=tools.slither.__doc__, structured_output=True)
    async def slither(path: str) -> dict:
        return await call(tools.slither, path)

    @server.tool(description=tools.forge_build.__doc__, structured_output=True)
    async def forge_build() -> dict:
        return await call(tools.forge_build)

    @server.tool(description=tools.forge_test.__doc__, structured_output=True)
    async def forge_test(match_test: str) -> dict:
        return await call(tools.forge_test, match_test)

    @server.tool(description=tools.git_log.__doc__, structured_output=True)
    async def git_log(path: str = ".") -> dict:
        return await call(tools.git_log, path)

    @server.tool(description=tools.git_diff.__doc__, structured_output=True)
    async def git_diff(rev: str) -> dict:
        return await call(tools.git_diff, rev)

    @server.tool(description=tools.list_files.__doc__, structured_output=True)
    async def list_files(pattern: str = "**/*") -> dict:
        return await call(tools.list_files, pattern)

    @server.tool(description=tools.read_file.__doc__, structured_output=True)
    async def read_file(path: str, start: int = 1, end: int | None = None) -> dict:
        return await call(tools.read_file, path, start, end)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Cassandra's workspace audit tools over MCP stdio")
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    try:
        server = create_server(args.workspace)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if os.name != "nt":
        _process.stop_tools_on_sigterm()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
