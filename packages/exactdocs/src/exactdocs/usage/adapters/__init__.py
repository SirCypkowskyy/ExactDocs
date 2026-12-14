"""Adapters of the usage domain, split by the direction of the call.

- ``driving/``: code that calls into usage, such as HTTP routes and MCP tools. It speaks to
  the domain only through the driving ports in ``usage.ports.driving``.
- ``driven/``: code usage calls out to, such as stores and clients. Each class implements a
  driven port from ``usage.ports.driven``, and the composition root
  (``exactdocs.bootstrap``) picks one.
"""
