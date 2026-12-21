# Claude compatibility

The local MCP server is stdio-based: run `python backend/mcp_server.py` with the project backend dependencies, the same database setting as the API, and an explicitly authorized `DRIFTWATCH_MCP_ORGANIZATION_ID`. Configure that command in an MCP-capable Claude client using its current local-server configuration format. Client configuration support differs; follow the client’s documentation. This repository does not include credentials or claim a verified Claude-client connection. MCP has no client authentication; use only with trusted local data and processes.
