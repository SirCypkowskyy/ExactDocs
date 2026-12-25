"""How the HTTP application puts the domains' routers and MCP tools together.

Private to bootstrap: ``http`` is the only caller of the routers, ``mcp`` of the MCP tools.

- ``identity``: the routes of sign-in, accounts, tokens and sharing, and who may call them.
- ``ingestion``: the routes of adding, syncing and removing libraries, their jobs and webhooks.
- ``mcp_adding``: ingestion's MCP tools, for the callers who may create libraries.
- ``reading``: the routes that browse, read, search and answer, and the usage they count to.
- ``retrieval``: the routes of retrieval modes and of the instance's AI settings.
"""
