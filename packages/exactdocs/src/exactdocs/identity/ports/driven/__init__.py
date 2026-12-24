"""Driven (secondary) ports: what identity needs from infrastructure.

Each module holds the ports of one topic; import them from this package.

- ``_accounts``: accounts, password hashing, API tokens and interface preferences.
- ``_external``: the links of external identities to accounts.
- ``_libraries``: who holds which role on which library, which are private, the access log.
- ``_providers``: the sign-in through an identity provider, and the role rules, which are about
  what a provider says of a person.
- ``_sign_in``: browser sessions, the sign-in throttle's log and the check of Cloudflare Access
  tokens.
"""

from exactdocs.identity.ports.driven._accounts import (
    AccountRepository,
    PasswordHasher,
    PreferencesRepository,
    TokenRepository,
)
from exactdocs.identity.ports.driven._external import (
    AttachOutcome,
    ExternalIdentityRepository,
    LinkOutcome,
)
from exactdocs.identity.ports.driven._libraries import (
    AccessLog,
    LibraryGrantRepository,
    PrivateLibraries,
)
from exactdocs.identity.ports.driven._providers import (
    RecomputeRoles,
    RoleRuleRepository,
    SecretBox,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.ports.driven._sign_in import (
    AccessAssertionVerifier,
    FailedSignInLog,
    SessionRepository,
)

__all__ = [
    "AccessAssertionVerifier",
    "AccessLog",
    "AccountRepository",
    "AttachOutcome",
    "ExternalIdentityRepository",
    "FailedSignInLog",
    "LibraryGrantRepository",
    "LinkOutcome",
    "PasswordHasher",
    "PreferencesRepository",
    "PrivateLibraries",
    "RecomputeRoles",
    "RoleRuleRepository",
    "SecretBox",
    "SessionRepository",
    "SignInAttemptRepository",
    "SignInProvider",
    "TokenRepository",
]
