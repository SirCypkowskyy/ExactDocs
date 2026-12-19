"""The identity stores in SQL, with SQLAlchemy Core: SQLite, libSQL and PostgreSQL alike.

One module per repository, grouped by the topics of the use cases: accounts, sign-in, external
identities, role rules and libraries. ``_tables`` describes the schema that the Alembic revisions
in ``exactdocs.bootstrap`` create, and ``_stamps`` stores times as text that sorts in time order.
The modules beside them hold the rows and role reads that several topics share.
"""

from exactdocs.identity.adapters.driven.sqlite._accounts import (
    SqliteAccountRepository,
    SqlitePreferencesRepository,
    SqliteTokenRepository,
)
from exactdocs.identity.adapters.driven.sqlite._external import SqliteExternalIdentityRepository
from exactdocs.identity.adapters.driven.sqlite._libraries import (
    SqliteAccessLog,
    SqliteLibraryGrantRepository,
    SqlitePrivateLibraries,
)
from exactdocs.identity.adapters.driven.sqlite._role_rules import SqliteRoleRuleRepository
from exactdocs.identity.adapters.driven.sqlite._sign_in import (
    SqliteFailedSignInLog,
    SqliteSessionRepository,
    SqliteSignInAttemptRepository,
)

__all__ = [
    "SqliteAccessLog",
    "SqliteAccountRepository",
    "SqliteExternalIdentityRepository",
    "SqliteFailedSignInLog",
    "SqliteLibraryGrantRepository",
    "SqlitePreferencesRepository",
    "SqlitePrivateLibraries",
    "SqliteRoleRuleRepository",
    "SqliteSessionRepository",
    "SqliteSignInAttemptRepository",
    "SqliteTokenRepository",
]
