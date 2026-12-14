"""Adapters of the identity domain, split by the direction of the call.

- ``driving/``: code that calls into identity, such as HTTP routes and MCP tools. It speaks to
  the domain only through the driving ports in ``identity.ports.driving``.
- ``driven/``: code identity calls out to, such as stores and clients. Each class implements a
  driven port from ``identity.ports.driven``, and the composition root
  (``exactdocs.bootstrap``) picks one.
"""
