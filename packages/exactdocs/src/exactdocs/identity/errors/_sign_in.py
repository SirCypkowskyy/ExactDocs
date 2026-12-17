"""Errors raised for external sign-in, account linking and library grants."""

from collections.abc import Sequence

from exactdocs_kernel import (
    BusyError,
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnauthenticatedError,
    ValidationError,
)


class UnknownSignInProviderError(NotFoundError):
    """No sign-in provider of this name is configured."""

    code = "unknown_provider"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("no sign-in provider of this name is configured")


class ExternalSignInFailedError(UnauthenticatedError):
    """An external sign-in could not be completed and proves nothing about who the caller is.

    The browser binding, the ``state``, the attempt's age, the code exchange or the ID token
    (signature, issuer, audience, times, ``nonce``) did not check out. Deliberately not told
    apart: the adapter logs the reason, the caller only learns to start again.
    """

    code = "sign_in_failed"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the sign-in could not be completed; start it again")


class SignInCancelledError(UnauthenticatedError):
    """The identity provider answered the sign-in with an error (the person cancelled, say)."""

    code = "sign_in_cancelled"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the identity provider did not sign you in")


class NotAllowedError(ForbiddenError):
    """The provider vouched for the person, who is in none of its allowed groups."""

    code = "not_allowed"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("not a member of an allowed group")


class AccountDisabledError(ForbiddenError):
    """An operator disabled the account an external identity is linked to."""

    code = "account_disabled"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("account disabled")


class UsernameUnavailableError(ConflictError):
    """A first external sign-in found no free username: neither its own nor ``<name>@<provider>``.

    The message is for the operator, who reads it in the person's report.
    """

    code = "username_unavailable"

    def __init__(self, taken: Sequence[str] = ()) -> None:
        """Create the error.

        Args:
            taken: The usernames tried, all taken; empty when the provider sent none usable.
        """
        detail = (
            f"the usernames {' and '.join(repr(name) for name in taken)} are taken"
            if taken
            else "the identity provider sent no usable username or email"
        )
        super().__init__(
            f"no account could be created: {detail}; an operator can free the name or set "
            "the provider's username_claim"
        )


class ProviderUnavailableError(BusyError):
    """The identity provider could not be reached, or answered in a way that cannot be used."""

    code = "provider_unavailable"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the identity provider cannot be reached; try again later", retry_after=30)


class AccessAssertionRefusedError(UnauthenticatedError):
    """A Cloudflare Access token that proves nothing: its signature, issuer, audience or times.

    Deliberately not told apart: the verifier logs the reason (never the token), and the request
    is treated as if it carried no token.
    """

    code = "access_assertion_refused"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the Cloudflare Access token was refused")


class ProviderAccessRevokedError(UnauthenticatedError):
    """The identity provider refused the stored refresh token: the grant was revoked or expired."""

    code = "provider_access_revoked"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the identity provider revoked the sign-in")


class ExternalAccountError(ConflictError):
    """The account signs in through an identity provider: it has no password to check or reset."""

    code = "external_account"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this account signs in through an identity provider and has no password")


class LibraryRoleRequiredError(ForbiddenError):
    """The caller's role on the library is too low for what they asked."""

    def __init__(self, needed: str) -> None:
        """Say which role is missing.

        Args:
            needed: The lowest library role that may do it.
        """
        super().__init__(f"this needs the {needed} role on the library")


class InvalidGrantError(ValidationError):
    """A library grant asks for something the sharing routes do not do."""

    code = "invalid_grant"

    def __init__(self, reason: str) -> None:
        """Say what is wrong.

        Args:
            reason: What is wrong with the grant.
        """
        super().__init__(reason)


class UnknownGrantError(NotFoundError):
    """The library has no grant for this user or group."""

    code = "unknown_grant"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the library has no such grant")


class GithubAccessDeniedError(ProviderAccessRevokedError):
    """GitHub refused organization/team admission or requires administrator action."""

    code = "github_access_denied"

    def __init__(self, reason: str, *, refusal_code: str = "github_access_denied") -> None:
        """Create a safe refusal containing only configured organization names.

        Args:
            reason: The fixed refusal message with the configured organization, if applicable.
            refusal_code: A known browser refusal code, optionally suffixed with a safe org.
        """
        self.code = refusal_code
        UnauthenticatedError.__init__(self, reason)


class NoLinkedAccountError(ForbiddenError):
    """A provider that creates no accounts vouched for an identity no account has linked."""

    code = "not_linked"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "no account is linked to this identity: sign in another way and link it under "
            "Account settings"
        )


class IdentityLinkedElsewhereError(ConflictError):
    """The identity a person tried to link to their account is linked to another account."""

    code = "identity_linked_elsewhere"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this identity is linked to another account")


class ProviderAlreadyLinkedError(ConflictError):
    """The account has an identity of this provider already (one per provider)."""

    code = "provider_linked"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("an identity of this provider is linked to the account already")


class ProviderNotLinkedError(NotFoundError):
    """The account has no identity of this provider to unlink."""

    code = "provider_not_linked"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("no identity of this provider is linked to the account")


class LastSignInMethodError(ConflictError):
    """Unlinking would take away the account's way in: the provider it was created through.

    An account without a password follows that provider (its role, groups and access), so it
    stays linked whatever else is.
    """

    code = "last_sign_in_method"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the account has no password and was created through this provider, which it signs "
            "in with and follows: it cannot be unlinked"
        )


class NoProviderIconError(NotFoundError):
    """The provider has no icon of its own for ExactDocs to serve (none, or a built-in one)."""

    code = "no_icon"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this sign-in provider has no icon of its own")


class LinkRefusedError(DomainError):
    """A link from Account settings came back from the provider and was refused.

    Carries where the browser goes back to (the link's ``return_to``) and why (``refusal``);
    the error's own code is the refusal's.
    """

    def __init__(self, refusal: DomainError, return_to: str) -> None:
        """Wrap the refusal.

        Args:
            refusal: Why the link was refused.
            return_to: The same-origin path the link was started from.
        """
        super().__init__(str(refusal))
        self.code = refusal.code
        self.refusal = refusal
        self.return_to = return_to
