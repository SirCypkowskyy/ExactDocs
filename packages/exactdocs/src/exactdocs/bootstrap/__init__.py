"""Composition root: the only package allowed to import more than one domain.

It picks adapters, wires domains to each other through ports, and builds the HTTP, MCP and CLI
entry points.

What goes where:

- ``container``, ``settings``, ``http``, ``mcp``, ``constants`` and ``cancellation`` stay at the
  top: the container itself, its settings, the two servers it serves and what all of them share.
- ``wiring/``: how the container builds each domain module.
- ``bridges/`` and ``connections/``: adapters that let one domain call another through ports.
- ``access/``: who may do what: callers, sign-in, MCP OAuth and the instance's secrets.
- ``serving/``: what REST and MCP need around the domains while they answer.
- ``storage/``: the application database and the files beside it; ``migrations/``: its
  Alembic revisions.
- ``indexes/``: which search and vector backends the settings pick.
- ``ai/``: AI model profiles, their SDKs and what starts them.
- ``network/``: outbound proxy and CA settings; ``telemetry/``: traces and metrics.
- ``cli/``: the ``exactdocs`` command line.
- ``skill/``: the agent skill file the server hands out.

A new module goes into the package whose list above names its job. When none fits, add a
package rather than a tenth module at the top.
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
