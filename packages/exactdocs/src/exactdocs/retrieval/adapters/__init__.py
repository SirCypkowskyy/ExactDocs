"""Adapters of the retrieval domain, split by the direction of the call.

- ``driving/``: code that calls into retrieval, such as HTTP routes and MCP tools. It speaks to
  the domain only through the driving ports in ``retrieval.ports.driving``.
- ``driven/``: code retrieval calls out to, such as stores and clients. Each class implements a
  driven port from ``retrieval.ports.driven``, and the composition root
  (``exactdocs.bootstrap``) picks one.
"""
