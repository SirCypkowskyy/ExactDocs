"""Sign-in through an identity provider, and an account's links to its providers."""

from typing import Protocol

from exactdocs.identity.dtos import (
    AccountProviders,
    AccountSummary,
    ExternalSignInResult,
    ExternalSignInStart,
    ExternalTokenIdentity,
    FinishExternalSignInCommand,
    ProviderIconFile,
    RevalidationReport,
    StartAccountLinkCommand,
    StartExternalSignInCommand,
)


class IdentifyExternalToken(Protocol):
    """Who an ID token of a sign-in provider acts as (MCP's OAuth); nothing is stored.

    Raises ``UnknownSignInProviderError`` for a name that is not configured,
    ``ExternalSignInFailedError`` for a token the provider does not vouch for,
    ``NotAllowedError`` for a person in no allowed group and ``AccountDisabledError``.
    """

    async def __call__(self, provider: str, token: str) -> ExternalTokenIdentity:
        """Run the use case.

        Args:
            provider: The provider's name.
            token: The ID token.

        Returns:
            The linked account, or, for a person who never signed in to the web UI, a caller
            named ``<provider>:<subject>`` that no account backs, and their verified groups.
        """
        ...


class StartExternalSignIn(Protocol):
    """Start a sign-in through a configured identity provider.

    Raises ``UnknownSignInProviderError`` for a name that is not configured and
    ``ProviderUnavailableError`` when the provider cannot be reached.
    """

    async def __call__(self, command: StartExternalSignInCommand) -> ExternalSignInStart:
        """Run the use case.

        Args:
            command: The provider and where to go once signed in.

        Returns:
            Where to send the browser, and the binding to hand it.
        """
        ...


class FinishExternalSignIn(Protocol):
    """Finish an external sign-in and start a session, or finish a link from Account settings.

    A sign-in refuses with ``ExternalSignInFailedError`` (forged, replayed, expired or invalid),
    ``SignInCancelledError``, ``NotAllowedError``, ``NoLinkedAccountError``,
    ``AccountDisabledError``, ``LastOperatorError``, ``UsernameUnavailableError``,
    ``ProviderAccessRevokedError`` or
    ``ProviderUnavailableError``; no session is created then. A link (an attempt started by
    ``StartAccountLink``) creates no session either way; once its attempt is found, a refusal is
    a ``LinkRefusedError`` naming where the browser goes back to.
    """

    async def __call__(
        self, command: FinishExternalSignInCommand, previous_token: str | None = None
    ) -> ExternalSignInResult:
        """Run the use case; ``previous_token`` (the caller's current session) is ended.

        Args:
            command: The callback and the browser's binding.
            previous_token: The caller's current session token, if any.

        Returns:
            The new session, and where to send the browser.

        Raises:
            AccountDisabledError: The linked account is disabled.
            LastOperatorError: The provider would demote the last enabled admin.
        """
        ...


class GetProviderIcon(Protocol):
    """Return a provider's own icon; ``UnknownSignInProviderError`` or ``NoProviderIconError``."""

    async def __call__(self, provider: str) -> ProviderIconFile:
        """Run the use case.

        Args:
            provider: The provider's name.

        Returns:
            The icon, as ExactDocs serves it.
        """
        ...


class ListAccountProviders(Protocol):
    """List the signed-in account's ways to sign in: its password, its providers, linked or not."""

    async def __call__(self, account: AccountSummary) -> AccountProviders:
        """Run the use case.

        Args:
            account: The signed-in account.

        Returns:
            Whether it has a password, and every provider with whether it is linked.
        """
        ...


class StartAccountLink(Protocol):
    """Start linking an identity of a provider to the signed-in account.

    The attempt is bound to the browser (the binding returned) and to the session that started
    it; the provider's callback then links instead of signing in (``FinishExternalSignIn``).
    Refuses with ``UnknownSignInProviderError``, ``ProviderAlreadyLinkedError``,
    ``NotSignedInError`` (no session to bind to) or ``ProviderUnavailableError``.
    """

    async def __call__(
        self, account: AccountSummary, command: StartAccountLinkCommand, session_token: str | None
    ) -> ExternalSignInStart:
        """Run the use case.

        Args:
            account: The signed-in account.
            command: The provider and where to come back to.
            session_token: The session the link is started from.

        Returns:
            The provider's authorization URL and the binding for the browser.
        """
        ...


class UnlinkProvider(Protocol):
    """Unlink the signed-in account's identity of a provider.

    Refuses with ``ProviderNotLinkedError``, or ``LastSignInMethodError`` for the provider an
    account without a password was created through.
    """

    async def __call__(self, account: AccountSummary, provider: str) -> AccountProviders:
        """Run the use case.

        Args:
            account: The signed-in account.
            provider: The provider's name.

        Returns:
            The account's providers afterwards.
        """
        ...


class RevalidateExternalAccounts(Protocol):
    """Check again the memberships of the external identities that are due."""

    async def __call__(self) -> RevalidationReport:
        """Run the use case.

        Returns:
            How many were extended, revoked and left as they were.
        """
        ...
