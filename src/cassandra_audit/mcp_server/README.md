# Cassandra MCP server

Run the official MCP SDK over stdio with a single workspace root.

```powershell
uv run --no-sync python -m cassandra_audit.mcp_server D:\path\to\workspace
```

The SDK calls its high-level server `MCPServer` in v2 and `FastMCP` in v1.
For in-process use, import from `cassandra_audit.mcp_server.tools` and pass the trusted
root as the keyword-only `workspace` argument.

```python
from cassandra_audit.mcp_server.tools import read_file, slither

excerpt = read_file("src/Vault.sol", 1, 20, workspace=workspace)
result = slither("src/Vault.sol", workspace=workspace)
```

Every tool returns a JSON-compatible object with an `ok` field. Failures
include an `error` code and either a `message` or captured command output.
`slither` returns `findings` with `check`, `impact`, `confidence`, `function`,
`lines`, and `description`. File ranges are inclusive and one-based.
`git_diff(rev)` compares tracked working-tree content with a commit.
`forge_test(match_test)` matches a Solidity test name exactly and succeeds only if Forge printed a `[PASS]` line for it (Forge itself exits 0 when no test matched). Put `forge` on PATH or in `.venv/Scripts`; tested with 1.11.0.

Install trusted compiler artifacts before using the tools. The offline tests
use Solidity 0.4.25 and 0.8.28. Each Slither run picks an installed compiler
that satisfies the target and its imports. The global solc selection stays
untouched.

```powershell
uv run --no-sync solc-select install 0.4.25 0.8.28
uv run --no-sync pytest tests/test_mcp_server.py --basetemp .swarm/b_mcp/tmp -p no:cacheprovider
```

The Vault fixture is original to this module. It uses no downloaded dataset.
Compiler versions are installed separately with
[solc-select](https://github.com/crytic/solc-select).

- shortcut: Slither accepts a single entry point with workspace-local Solidity imports. Add support for verified project remappings when those projects need Slither coverage.
- shortcut: Forge stages Solidity sources and a limited default profile, with a single compatible compiler. Expand the configuration allowlist when mixed-compiler projects or additional Foundry settings are needed.
- shortcut: Forge disables FFI and filesystem cheatcode permissions and omits dotenv files and inherited secrets. Forge's offline flag governs compiler acquisition. Add an OS-level network restriction before running projects that require untrusted fork or RPC isolation.
- shortcut: Git uses ordinary SHA-1 repositories rooted at the workspace. Add support for worktrees, shared object stores, SHA-256 repositories, and tracked links when those layouts are needed.
- shortcut: The workspace is assumed to remain stable during each call. Use filesystem snapshots or OS isolation for workspaces that can change adversarially during audits.
