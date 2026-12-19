"""Identity's stores on the instance's database, one per driven port ``build_identity`` fills."""

from dataclasses import dataclass
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.storage.database import is_postgres
from exactdocs.identity.adapters.driven.memory import InMemoryFailedSignInLog
from exactdocs.identity.adapters.driven.sqlite import (
    SqliteAccessLog,
    SqliteAccountRepository,
    SqliteExternalIdentityRepository,
    SqliteFailedSignInLog,
    SqliteLibraryGrantRepository,
    SqlitePreferencesRepository,
    SqlitePrivateLibraries,
    SqliteRoleRuleRepository,
    SqliteSessionRepository,
    SqliteSignInAttemptRepository,
    SqliteTokenRepository,
)
from exactdocs.identity.ports import (
    AccessLog,
    AccountRepository,
    ExternalIdentityRepository,
    FailedSignInLog,
    LibraryGrantRepository,
    PreferencesRepository,
    PrivateLibraries,
    RoleRuleRepository,
    SessionRepository,
    SignInAttemptRepository,
    TokenRepository,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityStores:
    """The identity domain's stores, named as ``IdentityModule.build`` takes them.

    The SQL adapters are one package of topic modules; building them here keeps
    ``build_identity`` to one origin for all of them.
    """

    repository: AccountRepository
    """Where accounts are stored."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    tokens: TokenRepository
    """Where API tokens are stored."""
    failures: FailedSignInLog
    """The log of failed sign-ins, for the throttle."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    library_grants: LibraryGrantRepository
    """Who holds which role on which library."""
    access_log: AccessLog
    """The log of grants, revocations, ownership transfers and deletions."""
    attempts: SignInAttemptRepository
    """Where started external sign-ins wait for their callback."""
    preferences: PreferencesRepository
    """Each account's interface preferences."""
    role_rules: RoleRuleRepository
    """The role rules stored by admins; the identity providers read them too."""
    private_libraries: PrivateLibraries
    """Which libraries are private."""

    @classmethod
    def on(cls, engine: AsyncEngine) -> Self:
        """Build every store on the instance's database.

        Args:
            engine: The database.

        Returns:
            The stores, each on ``engine``.
        """
        return cls(
            repository=SqliteAccountRepository(engine=engine),
            sessions=SqliteSessionRepository(engine=engine),
            tokens=SqliteTokenRepository(engine=engine),
            # Shared by every process on PostgreSQL; one process serves on SQLite.
            failures=SqliteFailedSignInLog(engine=engine)
            if is_postgres(engine)
            else InMemoryFailedSignInLog(),
            externals=SqliteExternalIdentityRepository(engine=engine),
            library_grants=SqliteLibraryGrantRepository(engine=engine),
            access_log=SqliteAccessLog(engine=engine),
            attempts=SqliteSignInAttemptRepository(engine=engine),
            preferences=SqlitePreferencesRepository(engine=engine),
            role_rules=SqliteRoleRuleRepository(engine=engine),
            private_libraries=SqlitePrivateLibraries(engine=engine),
        )
