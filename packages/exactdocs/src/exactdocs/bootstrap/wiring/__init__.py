"""How the container builds each domain module and connects the domains.

- ``catalog``: the persistence adapters for catalog reads and writes.
- ``generation``: one spend ledger and the right cache access for retrieval's AI calls.
- ``identity``: identity connected to sign-in providers and usage reporting.
- ``identity_resources``: identity resources owned by the server.
- ``ingestion``: the import pipeline, sharing its library locks with ingestion.
- ``operations``: driving ports that need more than one domain.
- ``read_side``: the catalog and retrieval modules the server and read-only MCP tools share.
- ``worker``: the DBOS worker connected to ingestion and the workflow database.
- ``repo_guidance``: glue between the repo guidance setting and ingestion's ``reprocess`` job.
"""
