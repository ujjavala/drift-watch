# Claude compatibility

The local MCP server is stdio-based: run `python backend/mcp_server.py` with the project backend dependencies, the same database setting as the API, and an explicitly authorized `DRIFTWATCH_MCP_ORGANIZATION_ID`. Configure that command in an MCP-capable Claude client using its current local-server configuration format. Client configuration support differs; follow the client’s documentation.

In the local smoke test, Claude Code 2.1.71 reported the DriftWatch MCP server connected. A Claude agent turn was attempted but stopped before inference or tool use because the account reported insufficient credits; this verifies transport only, not agent tool invocation. MCP has no client authentication; use only with trusted local data and processes.
