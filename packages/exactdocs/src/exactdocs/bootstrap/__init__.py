"""Composition root: the only package allowed to import more than one domain.

It picks adapters, wires domains to each other through ports, and builds the HTTP, MCP and CLI
entry points.

What goes where:

- ``container``, ``settings``, ``http``, ``mcp``, ``constants``, ``errors`` and ``cancellation``
  stay at the top: the container itself, its settings, the two servers it serves and what all of
  them share. ``_indexes`` sits beside them: the pick of the database's own search and vector
  adapters, private to the read side.
- ``_wire/``: how the container builds each domain module, how it starts the AI models, and
  the worker and release check it runs beside them. Private to bootstrap: each builder has
  one caller.
- ``_routes/``: how ``http`` adds identity's and ingestion's routers and who may call them.
  Private to bootstrap too.
- ``bridges/``: adapters that connect one domain's driven port to another domain's driving port.
- ``connections/``: the set of bridges one domain is built with, made from the modules of the
  domains it asks.
- ``operations/``: use cases that need two domains, built on the driving ports of both.
- ``access/``: who may do what: callers, library roles, sign-in and MCP OAuth.
- ``secrets/``: the instance's secret key and what is sealed or derived with it.
- ``serving/``: what REST and MCP need around the domains while they answer requests: the
  REST envelope, probes, tool arguments, usage counting and the release check.
- ``storage/``: the application database and the files beside it; ``migrations/``: its
  Alembic revisions.
- ``indexes/``: which search and vector backends the settings pick.
- ``ai/``: AI model profiles, their SDKs and the local runtime.
- ``network/``: outbound proxy and CA settings; ``telemetry/``: traces and metrics.
- ``cli/``: the ``exactdocs`` command line.
- ``skill/``: the agent skill file the server hands out.

A new module goes into the package whose list above names its job. When none fits, add a
package rather than a tenth module at the top.

Docs: [Domains and boundaries](https://sircypkowskyy.github.io/ExactDocs/architecture/domains/),
[Persistence](https://sircypkowskyy.github.io/ExactDocs/architecture/persistence/), [Telemetry](https://sircypkowskyy.github.io/ExactDocs/architecture/telemetry/).
"""

import os
import sys

# The server locks files with `fcntl` and stops git with `os.killpg`, and Python on native Windows
# has neither (#775): say so in one line before the first import that would fail.
if sys.platform == "win32":  # ruff: ignore[non-empty-init-module]
    message = (
        "ExactDocs runs on Linux and macOS. On Windows, run it with Docker or inside WSL2: "
        "https://sircypkowskyy.github.io/ExactDocs/getting-started/#supported-platforms"
    )
    raise SystemExit(message)

# No outbound connections the operator did not configure (RUN-03): FastMCP would otherwise
# check PyPI for updates. Forced, not defaulted: an inherited value must not turn it back on.
# Set before anything imports fastmcp.
os.environ["FASTMCP_CHECK_FOR_UPDATES"] = "off"  # ruff: ignore[non-empty-init-module]

# Bridges are exported by bootstrap.bridges. The composition root exports no adapters.
__all__ = []
