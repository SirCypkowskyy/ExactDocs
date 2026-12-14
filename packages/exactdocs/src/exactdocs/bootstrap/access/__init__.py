"""Who may do what: callers, library roles, sign-in, MCP OAuth and the instance's secrets.

- ``caller``: who is making the current request, for library roles.
- ``unrestricted``: library roles for a process the owner runs (``serve --stdio``).
- ``sign_in``: identity providers from the settings, and the revalidation loop.
- ``mcp_oauth``: OAuth for MCP hosts that cannot paste an API token.
- ``secret_box``: the instance's secret box (Fernet).
- ``instance_secrets``: open instance secrets and derive purpose-specific cache keys.
- ``keys``: open the provider box and derive the two retrieval cache keys.
"""
