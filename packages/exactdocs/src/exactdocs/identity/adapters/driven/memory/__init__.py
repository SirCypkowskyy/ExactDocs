"""The identity stores in this process's memory, one module per store.

All but one are for tests: ``InMemoryFailedSignInLog`` is the sign-in throttle's log on SQLite.
They are grouped by the topics of the SQL stores. ``InMemoryExternalIdentityRepository`` and the
rule store it makes work on the same accounts: ``_role_edits`` reads and changes those for both.
"""

from exactdocs.identity.adapters.driven.memory._accounts import (
    InMemoryAccountRepository,
    InMemoryPreferencesRepository,
    InMemoryTokenRepository,
)
from exactdocs.identity.adapters.driven.memory._external import InMemoryExternalIdentityRepository
from exactdocs.identity.adapters.driven.memory._libraries import (
    InMemoryAccessLog,
    InMemoryLibraryGrantRepository,
    InMemoryPrivateLibraries,
)
from exactdocs.identity.adapters.driven.memory._role_rules import InMemoryRoleRuleRepository
from exactdocs.identity.adapters.driven.memory._sign_in import (
    InMemoryFailedSignInLog,
    InMemorySessionRepository,
    InMemorySignInAttemptRepository,
)

__all__ = [
    "InMemoryAccessLog",
    "InMemoryAccountRepository",
    "InMemoryExternalIdentityRepository",
    "InMemoryFailedSignInLog",
    "InMemoryLibraryGrantRepository",
    "InMemoryPreferencesRepository",
    "InMemoryPrivateLibraries",
    "InMemoryRoleRuleRepository",
    "InMemorySessionRepository",
    "InMemorySignInAttemptRepository",
    "InMemoryTokenRepository",
]
