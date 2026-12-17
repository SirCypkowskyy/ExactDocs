"""Use cases that need two domains, built on the driving ports of both.

A module goes here when it wraps one domain's driving port and adds another domain's data or
queues another domain's work, so that REST, MCP and the CLI call one port. An adapter that lets
a domain call another through its own driven port is a bridge and goes into ``bridges/``.

- ``library``: ``LibraryOperations``, which builds the ports below for the container.
- ``library_filters``: library list filters that need retrieval's and ingestion's data.
- ``version_counts``: chunk counts of a library's versions list.
- ``repo_guidance``: save the repo guidance setting, then queue ingestion's ``reprocess`` job.
- ``embedding``: save an AI provider, then queue ingestion's ``embed`` jobs.
"""
