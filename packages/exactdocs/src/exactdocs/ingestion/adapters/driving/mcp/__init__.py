"""MCP adapter for ingestion (#613): people who may create libraries add them from their agent.

Two tools, ``add_docs`` and ``import_status``, over the driving ports the REST adapter uses
(``add_library``, ``add_version``, ``sync_library``, ``get_job``, ``list_jobs``). Both carry
FastMCP's component-level ``auth``: a caller it refuses does not see them in ``tools/list``, and a
call by name answers as for a tool that does not exist.

An agent's arguments may come from a prompt injection in docs it read, so a source is checked
before anything is fetched: an ``https://`` URL without credentials or a port, on a host of the
allowlist, whose name resolves to public addresses only; or a library that exists. There is no
credential argument and nothing here removes anything. Answers are a line per job and start with
the untrusted-content notice: they repeat ref names, which come from the repositories.
"""

from exactdocs.ingestion.adapters.driving.mcp._checks import (
    ResolveHost,
    check_addresses,
    parse_source,
    resolve_addresses,
)
from exactdocs.ingestion.adapters.driving.mcp._known_library import KnownLibrary
from exactdocs.ingestion.adapters.driving.mcp._registration import register_tools
from exactdocs.ingestion.adapters.driving.mcp._source import Source

__all__ = [
    "KnownLibrary",
    "ResolveHost",
    "Source",
    "check_addresses",
    "parse_source",
    "register_tools",
    "resolve_addresses",
]
