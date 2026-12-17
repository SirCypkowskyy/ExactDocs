"""The CLI commands that open the database themselves; every other one is a REST client.

Only the tests read this list: they pin the split that
``bootstrap/cli/commands/remote/options.py`` describes.
"""

from typing import Final

LOCAL_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "serve",
        "reindex",
        "backup",
        "restore",
        "move-to-postgresql",
        "admin create",
        "admin reset-password",
        "user create",
        "user disable",
        "user enable",
        "user reset-password",
        "ai check",
        "ai estimate",
        # The mode rules need an operator's session over REST, like the accounts (#731).
        "ai modes list",
        "ai modes allow",
        "ai modes reset",
        "index check",
        "index rebuild",
        "models pull",
    }
)
"""CLI commands that work on the local data directory instead of calling a server."""
