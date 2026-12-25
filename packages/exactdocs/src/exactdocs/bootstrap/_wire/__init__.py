"""How the container builds each domain module and what runs beside them.

Private to bootstrap: each builder here has one caller, the container or the read side.

- ``catalog``: the persistence adapters for catalog reads and writes.
- ``generation``: one spend ledger and the right cache access for retrieval's AI calls.
- ``git``: the system ``git``, with the instance's limits, proxy and known hosts, for the
  adapters a caller did not hand in.
- ``wired_git``: what ``git`` returns: the git adapters and their work folder.
- ``identity``: identity connected to sign-in providers and usage reporting.
- ``wired_identity``: what ``identity`` returns: the domain with its policy and HTTP client.
- ``ingestion``: the import pipeline, sharing its library locks with ingestion, and its markups.
- ``read_side``: the catalog and retrieval modules the server and read-only MCP tools share.
- ``ai_startup``: validate AI settings and warm the models this process uses.
- ``worker``: what runs beside requests: the DBOS worker and the release check.
- ``executors``: the worker's executor IDs when processes share a PostgreSQL database.
"""
