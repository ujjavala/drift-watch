# GitHub Copilot compatibility

In a VS Code environment that supports MCP servers, configure a local stdio server to launch `python backend/mcp_server.py` with the repository's backend dependencies, database path, and an explicitly authorized `DRIFTWATCH_MCP_ORGANIZATION_ID`. Copilot MCP support depends on client/version/settings. No Copilot client integration was exercised here; this is configuration guidance, not a verified connection. MCP has no client authentication; use only with trusted local data and processes.
