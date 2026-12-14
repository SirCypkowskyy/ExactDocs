"""How the container builds each domain module and what runs beside them.

- ``catalog``: the persistence adapters for catalog reads and writes.
- ``generation``: one spend ledger and the right cache access for retrieval's AI calls.
- ``identity``: identity connected to sign-in providers and usage reporting.
- ``wired_identity``: what ``identity`` returns: the domain with its policy and HTTP client.
- ``ingestion``: the import pipeline, sharing its library locks with ingestion.
- ``read_side``: the catalog and retrieval modules the server and read-only MCP tools share.
- ``worker``: what runs beside requests: the DBOS worker and the release check.
- ``executors``: the worker's executor IDs when processes share a PostgreSQL database.
"""
