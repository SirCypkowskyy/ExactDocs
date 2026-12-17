"""The sign-in ports, built together so ``IdentityModule.build`` names one module for them."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from exactdocs.identity.models import AccessPolicy, SignInPolicy
from exactdocs.identity.ports.driven import (
    AccessAssertionVerifier,
    AccountRepository,
    ExternalIdentityRepository,
    FailedSignInLog,
    PasswordHasher,
    SessionRepository,
    TokenRepository,
)
from exactdocs.identity.ports.driving import (
    Authenticate,
    CreateFirstAdmin,
    GetSessionState,
    GetSetupState,
    IdentifyAccessCaller,
    IdentifyCaller,
    IdentifyToken,
    SignIn,
    SignOut,
)
from exactdocs.identity.use_cases._sign_in._access import IdentifyAccessCallerUseCase
from exactdocs.identity.use_cases._sign_in._callers import (
    GetSessionStateUseCase,
    IdentifyCallerUseCase,
    IdentifyTokenUseCase,
)
from exactdocs.identity.use_cases._sign_in._local import (
    AuthenticateUseCase,
    CreateFirstAdminUseCase,
    GetSetupStateUseCase,
    SignInUseCase,
    SignOutUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInOperations:
    """Setup, signing in and out, and telling who the caller is."""

    get_setup_state: GetSetupState
    """Tell whether the first admin is still to be created."""
    create_first_admin: CreateFirstAdmin
    """Create the first admin account (once)."""
    authenticate: Authenticate
    """Check a username and password, under the sign-in throttle."""
    sign_in: SignIn
    """Exchange credentials for a browser session."""
    sign_out: SignOut
    """End a browser session."""
    identify_caller: IdentifyCaller
    """Resolve a session token to its account."""
    identify_access_caller: IdentifyAccessCaller
    """Resolve a Cloudflare Access token to its account (refuses every token when not set up)."""
    get_session_state: GetSessionState
    """Tell the UI whether setup is due and who is signed in."""
    identify_token: IdentifyToken
    """Resolve an API token to its account."""

    @classmethod
    def build(
        cls,
        *,
        repository: AccountRepository,
        sessions: SessionRepository,
        tokens: TokenRepository,
        hasher: PasswordHasher,
        failures: FailedSignInLog,
        externals: ExternalIdentityRepository,
        clock: Clock,
        policies: Mapping[str, SignInPolicy],
        access_verifier: AccessAssertionVerifier | None,
        access_policy: AccessPolicy | None,
    ) -> Self:
        """Build the sign-in ports around the given driven adapters.

        Args:
            repository: Where accounts are stored.
            sessions: Where browser sessions are stored.
            tokens: Where API tokens are stored.
            hasher: The password hasher.
            failures: The log of failed sign-ins, for the throttle.
            externals: The links of external identities to accounts.
            clock: The current time.
            policies: The sign-in providers' policies, by name.
            access_verifier: Checks Cloudflare Access tokens; ``None`` when Access is off.
            access_policy: Who Cloudflare Access signs in; given with ``access_verifier``.

        Returns:
            The ports, wired.
        """
        authenticate = AuthenticateUseCase(
            repository=repository, hasher=hasher, failures=failures, clock=clock
        )
        identify_caller = IdentifyCallerUseCase(
            sessions=sessions, accounts=repository, externals=externals, clock=clock
        )
        identify_access_caller = IdentifyAccessCallerUseCase(
            verifier=access_verifier,
            policy=access_policy,
            accounts=repository,
            externals=externals,
            clock=clock,
        )
        return cls(
            get_setup_state=GetSetupStateUseCase(repository=repository),
            create_first_admin=CreateFirstAdminUseCase(
                repository=repository, hasher=hasher, clock=clock
            ),
            authenticate=authenticate,
            sign_in=SignInUseCase(authenticate=authenticate, sessions=sessions, clock=clock),
            sign_out=SignOutUseCase(sessions=sessions),
            identify_caller=identify_caller,
            identify_access_caller=identify_access_caller,
            get_session_state=GetSessionStateUseCase(
                accounts=repository,
                identify_caller=identify_caller,
                policies=policies,
                identify_access=None if access_policy is None else identify_access_caller,
                access_sign_out_url=None if access_policy is None else access_policy.sign_out_url,
            ),
            identify_token=IdentifyTokenUseCase(
                tokens=tokens, accounts=repository, externals=externals, clock=clock
            ),
        )
