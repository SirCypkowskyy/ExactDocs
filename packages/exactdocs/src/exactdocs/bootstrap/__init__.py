"""Composition root: the only package allowed to import more than one domain.

It picks adapters, wires domains to each other through ports, and builds the HTTP, MCP and CLI
entry points.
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
