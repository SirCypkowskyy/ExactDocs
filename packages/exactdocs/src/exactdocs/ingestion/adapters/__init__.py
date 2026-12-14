"""Adapters of the ingestion domain, split by the direction of the call.

- ``driving/``: code that calls into ingestion, such as the job worker, HTTP routes and MCP
  tools. It speaks to the domain only through the driving ports in ``ingestion.ports.driving``.
- ``driven/``: code ingestion calls out to, such as git, converters and stores. Each class
  implements a driven port from ``ingestion.ports.driven``; the composition root
  (``exactdocs.bootstrap``) picks one.
"""
