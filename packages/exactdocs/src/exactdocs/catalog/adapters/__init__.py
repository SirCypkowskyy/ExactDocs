"""Adapters of the catalog domain, split by the direction of the call.

- ``driving/``: code that calls into catalog, such as HTTP routes and MCP tools. It speaks to
  the domain only through the driving ports in ``catalog.ports.driving``.
- ``driven/``: code catalog calls out to, such as stores and clients. Each class implements a
  driven port from ``catalog.ports.driven``, and the composition root
  (``exactdocs.bootstrap``) picks one.
"""
