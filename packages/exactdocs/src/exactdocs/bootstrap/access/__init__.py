"""Who may do what: callers, library roles, sign-in and MCP OAuth.

- ``caller``: who is making the current request, for library roles.
- ``unrestricted``: library roles for a process the owner runs (``serve --stdio``).
- ``sign_in``: identity providers from the settings, and the revalidation loop.
- ``mcp_oauth``: OAuth for MCP hosts that cannot paste an API token.
- ``identity_stores``: identity's stores on the instance's database.
"""
