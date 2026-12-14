"""Connect identity to sign-in providers and usage reporting."""

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.access.caller import (
    current_account_id,
    current_api_identity,
    current_external_identity,
)
from exactdocs.bootstrap.access.instance_secrets import secret_box
from exactdocs.bootstrap.access.sign_in import (
    SignInStandIns,
    cloudflare_access,
    sign_in_client,
    sign_in_providers,
)
from exactdocs.bootstrap.bridges import (
    IdentityAccessPolicy,
    IdentityLeaderboardPeople,
    IdentitySearchers,
)
from exactdocs.bootstrap.constants import SIGN_IN_TOKENS_PURPOSE
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import is_postgres
from exactdocs.bootstrap.wiring.identity_resources import WiredIdentity
from exactdocs.identity import IdentityModule
from exactdocs.identity.adapters.driven.argon2id import Argon2idPasswordHasher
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
from exactdocs.identity.models import LibraryCreationPolicy, LibraryRole
from exactdocs.usage import UsageModule
from exactdocs.usage.adapters.driven.sqlite import SqliteUsageCounts
from exactdocs.usage.models import Retention, UsagePolicy
from exactdocs_kernel import Clock, SystemClock


def build_identity(
    settings: Settings, engine: AsyncEngine, stand_ins: SignInStandIns
) -> WiredIdentity:
    """Wire the identity domain, with the configured identity providers.

    Args:
        settings: The runtime configuration.
        engine: The database.
        stand_ins: Replace the domain's time and the providers' network (tests).

    Returns:
        The module, shared access policy, searchers and provider client.
    """
    clock = stand_ins.clock or SystemClock()
    wanted = settings.auth.providers or settings.auth.cloudflare_access is not None
    client = sign_in_client(stand_ins.transport, outbound_network(settings)) if wanted else None
    rules = SqliteRoleRuleRepository(engine=engine)
    providers, policies = sign_in_providers(settings, client, clock, rules) if client else ({}, {})
    access = cloudflare_access(settings, client, clock) if client else None
    creation = settings.auth.library_creation
    identity = IdentityModule.build(
        library_creation=None
        if creation is None
        else LibraryCreationPolicy(users=creation.users, groups=creation.groups),
        repository=SqliteAccountRepository(engine=engine),
        sessions=SqliteSessionRepository(engine=engine),
        tokens=SqliteTokenRepository(engine=engine),
        hasher=Argon2idPasswordHasher(),
        # Shared by every process on PostgreSQL; one process serves on SQLite.
        failures=SqliteFailedSignInLog(engine=engine)
        if is_postgres(engine)
        else InMemoryFailedSignInLog(),
        externals=SqliteExternalIdentityRepository(engine=engine),
        library_grants=SqliteLibraryGrantRepository(engine=engine),
        access_log=SqliteAccessLog(engine=engine),
        attempts=SqliteSignInAttemptRepository(engine=engine),
        box=secret_box(settings, SIGN_IN_TOKENS_PURPOSE),
        clock=clock,
        preferences=SqlitePreferencesRepository(engine=engine),
        providers=providers,
        policies=policies,
        access_verifier=None if access is None else access[0],
        access_policy=None if access is None else access[1],
        role_rules=rules,
        private_libraries=SqlitePrivateLibraries(engine=engine),
        default_library_role=None
        if settings.auth.default_library_role is None
        else LibraryRole(settings.auth.default_library_role),
    )
    searchers = IdentitySearchers(
        get_memberships=identity.get_memberships,
        caller=current_account_id,
        external_identity=current_external_identity,
    )
    return WiredIdentity(
        module=identity, access=_access_policy(identity), searchers=searchers, client=client
    )


def _access_policy(identity: IdentityModule) -> IdentityAccessPolicy:
    """Build the library roles the catalog, ingestion and retrieval ask identity for.

    Args:
        identity: The identity domain.

    Returns:
        The policy; its caller is the account of the current request.
    """
    return IdentityAccessPolicy(
        resolve_library_roles=identity.resolve_library_roles,
        can_create_library=identity.can_create_library,
        claim_library=identity.claim_library,
        drop_library_grants=identity.drop_library_grants,
        mark_library_private=identity.mark_library_private,
        caller=current_account_id,
        external_identity=current_external_identity,
        api_identity=current_api_identity,
    )


def build_usage(
    settings: Settings, engine: AsyncEngine, identity: WiredIdentity, clock: Clock | None
) -> UsageModule:
    """Build the usage domain: its counts in the database, people and library roles from identity.

    Args:
        settings: The runtime configuration: the people leaderboard and the retention.
        engine: The database.
        identity: The identity domain.
        clock: The current time; the system's UTC clock when ``None``.

    Returns:
        The module.
    """
    return UsageModule.build(
        counts=SqliteUsageCounts(engine=engine),
        people=IdentityLeaderboardPeople(
            find_leaderboard_people=identity.module.find_leaderboard_people
        ),
        libraries=identity.access,
        clock=clock or SystemClock(),
        policy=UsagePolicy(
            people_leaderboard=settings.usage.people_leaderboard,
            retention=Retention(months=settings.usage.retention_months),
        ),
    )
