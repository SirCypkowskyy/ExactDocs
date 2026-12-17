"""Local commands run on this machine without calling an ExactDocs server over REST.

Some open the database. Others, such as ``skill``, only print a packaged file.

Only the tests read this list: they pin the split that
``bootstrap/cli/commands/remote/rest.py`` describes.
"""

from typing import Final

LOCAL_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "serve",
        "skill",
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
        # Managing mode rules over REST requires an operator session, like accounts (#731).
        "ai modes list",
        "ai modes allow",
        "ai modes reset",
        "index check",
        "index rebuild",
        "models pull",
    }
)
"""Commands registered under local/ rather than remote/."""
