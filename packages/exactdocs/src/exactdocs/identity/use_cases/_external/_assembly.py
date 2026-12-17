"""The external sign-in use cases, built together with the adapters and parts they share."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from exactdocs.identity.models import SignInPolicy
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SecretBox,
    SessionRepository,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.ports.driving import (
    FinishExternalSignIn,
    GetProviderIcon,
    IdentifyCaller,
    IdentifyExternalToken,
    ListAccountProviders,
    RevalidateExternalAccounts,
    StartAccountLink,
    StartExternalSignIn,
    UnlinkProvider,
)
from exactdocs.identity.use_cases._external._attempts import (
    StartAccountLinkUseCase,
    StartExternalSignInUseCase,
)
from exactdocs.identity.use_cases._external._callback import FinishExternalSignInUseCase
from exactdocs.identity.use_cases._external._identities import IdentityAccounts
from exactdocs.identity.use_cases._external._links import (
    GetProviderIconUseCase,
    ListAccountProvidersUseCase,
    UnlinkProviderUseCase,
)
from exactdocs.identity.use_cases._external._revalidation import (
    RevalidateExternalAccountsUseCase,
)
from exactdocs.identity.use_cases._external._tokens import IdentifyExternalTokenUseCase
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalSignInUseCases:
    """Sign-in through identity providers, the identities linked to an account, and their checks."""

    identify_external_token: IdentifyExternalToken
    """Resolve an ID token of a sign-in provider (MCP's OAuth) to who it acts as."""
    start_external_sign_in: StartExternalSignIn
    """Start a sign-in through a configured identity provider."""
    finish_external_sign_in: FinishExternalSignIn
    """Finish an external sign-in (the provider's callback) and start a session, or a link."""
    get_provider_icon: GetProviderIcon
    """Return a provider's own icon, for ExactDocs to serve."""
    list_account_providers: ListAccountProviders
    """List the signed-in account's providers, linked or not."""
    start_account_link: StartAccountLink
    """Start linking an identity of a provider to the signed-in account."""
    unlink_provider: UnlinkProvider
    """Unlink the signed-in account's identity of a provider (never its last way in)."""
    revalidate_external_accounts: RevalidateExternalAccounts
    """Check again the memberships of the external identities that are due."""

    @classmethod
    def build(
        cls,
        *,
        providers: Mapping[str, SignInProvider],
        policies: Mapping[str, SignInPolicy],
        attempts: SignInAttemptRepository,
        repository: AccountRepository,
        externals: ExternalIdentityRepository,
        sessions: SessionRepository,
        box: SecretBox,
        clock: Clock,
        identify_caller: IdentifyCaller,
        rules: RoleRules,
    ) -> Self:
        """Build the external sign-in ports around the given driven adapters.

        Args:
            providers: The configured identity providers, by name.
            policies: Their policies, by the same names.
            attempts: Where started external sign-ins wait for their callback.
            repository: Where accounts are stored.
            externals: The links of external identities to accounts.
            sessions: Where browser sessions are stored.
            box: Seals the refresh tokens of external identities.
            clock: The current time.
            identify_caller: Resolves the session a link comes back with to its account.
            rules: The role rules in force.

        Returns:
            The ports, wired.
        """
        return cls(
            identify_external_token=IdentifyExternalTokenUseCase(
                providers=providers,
                policies=policies,
                accounts=repository,
                externals=externals,
                clock=clock,
                rules=rules,
            ),
            start_external_sign_in=StartExternalSignInUseCase(
                providers=providers, policies=policies, attempts=attempts, clock=clock
            ),
            finish_external_sign_in=FinishExternalSignInUseCase(
                providers=providers,
                policies=policies,
                attempts=attempts,
                accounts=repository,
                externals=externals,
                sessions=sessions,
                identify_caller=identify_caller,
                clock=clock,
                identities=IdentityAccounts(
                    accounts=repository,
                    externals=externals,
                    sessions=sessions,
                    box=box,
                    clock=clock,
                    rules=rules,
                ),
            ),
            get_provider_icon=GetProviderIconUseCase(policies=policies),
            list_account_providers=ListAccountProvidersUseCase(
                policies=policies, accounts=repository, externals=externals
            ),
            start_account_link=StartAccountLinkUseCase(
                providers=providers,
                policies=policies,
                attempts=attempts,
                externals=externals,
                clock=clock,
            ),
            unlink_provider=UnlinkProviderUseCase(
                policies=policies, accounts=repository, externals=externals
            ),
            revalidate_external_accounts=RevalidateExternalAccountsUseCase(
                providers=providers,
                policies=policies,
                accounts=repository,
                externals=externals,
                sessions=sessions,
                box=box,
                clock=clock,
                rules=rules,
            ),
        )
