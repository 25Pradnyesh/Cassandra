# Cassandra MCP server

Run the official MCP SDK over stdio with a single workspace root.

```powershell
uv run --no-sync python -m cassandra_audit.mcp_server D:\path\to\workspace
```

The SDK calls its high-level server `MCPServer` in v2 and `FastMCP` in v1.
For in-process use, import from `cassandra_audit.mcp_server.tools` and pass the trusted
root as the keyword-only `workspace` argument.

```python
from cassandra_audit.mcp_server.tools import slither

result = slither("src/Vault.sol", workspace=workspace)
```

Every tool returns a JSON-compatible object with an `ok` field. Failures
include an `error` code and either a `message` or captured command output.
`slither` returns `findings` with `check`, `impact`, `confidence`, `function`,
`lines`, and `description`.

The Foundry tool was removed, and commit `5322d4d` still has it.

Install trusted compiler artifacts before using Slither. The offline tests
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

- shortcut: Slither checks one file at a time. It follows the imports and remappings of its project, but only to files inside that project.
- shortcut: The workspace is assumed to remain stable during each call. Use filesystem snapshots or OS isolation for workspaces that can change adversarially during audits.
