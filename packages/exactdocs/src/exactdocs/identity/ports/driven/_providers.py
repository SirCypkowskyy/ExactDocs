"""The sign-in through an identity provider, and the role rules on what it says of a person."""

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol

from exactdocs.identity.models import (
    AccountId,
    ExternalClaims,
    ExternalGrant,
    Role,
    RoleRule,
    RoleSnapshot,
    SignInAttempt,
)


class SignInProvider(Protocol):
    """One configured identity provider, spoken to in its own protocol (OIDC today).

    The adapter validates everything the provider sends (the ID token's signature, issuer,
    audience, times and nonce) before it returns claims. It raises ``ProviderUnavailableError``
    when the provider cannot be reached or answers unusably, ``ExternalSignInFailedError`` when
    what it sent does not check out, and ``ProviderAccessRevokedError`` when it refuses a
    refresh token. It never logs or raises with a token.
    """

    async def authorization_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        """Return where to send the browser to sign in (authorization code flow, PKCE S256).

        Only the S256 challenge of ``code_verifier`` leaves the server here.

        Args:
            state: Comes back unchanged with the code.
            nonce: Must come back in the ID token.
            code_verifier: The attempt's PKCE verifier.

        Returns:
            The provider's authorization URL with every parameter.
        """
        ...

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalGrant:
        """Trade the authorization code for tokens and return the validated claims.

        Args:
            code: The authorization code from the callback.
            code_verifier: The attempt's PKCE verifier.
            nonce: The attempt's nonce, which the ID token must hold.

        Returns:
            Who signed in, their groups and the refresh token (if any).
        """
        ...

    async def verify_id_token(self, id_token: str) -> ExternalClaims:
        """Validate an ID token this provider issued to ExactDocs and return its claims.

        The checks are those of ``exchange`` except the ``nonce`` (the token comes from the MCP
        OAuth proxy's own sign-in, long after the browser's attempt).

        Args:
            id_token: The ID token, as the provider issued it.

        Returns:
            Who the token is about, and their groups.
        """
        ...

    async def refresh(self, refresh_token: str, *, subject: str) -> ExternalGrant:
        """Use a refresh token to read the person's claims again.

        Args:
            refresh_token: The stored refresh token.
            subject: Whom the token belongs to: claims of anyone else are refused.

        Returns:
            The current claims and the refresh token to keep (a rotated one, or the same).
        """
        ...


class SecretBox(Protocol):
    """Seals the refresh tokens of external identities (bootstrap's box, its own HKDF purpose).

    Nothing here logs or raises with a token or a sealed text; ``open`` raises
    ``exactdocs_kernel.SealedTextUnreadableError`` for a text it cannot open.
    """

    def seal(self, plaintext: str) -> str:
        """Encrypt and authenticate a token.

        Args:
            plaintext: The token.

        Returns:
            The sealed text, safe to store.
        """
        ...

    def open(self, sealed: str) -> str:
        """Decrypt a sealed token.

        Args:
            sealed: What ``seal`` returned.

        Returns:
            The token.
        """
        ...


class SignInAttemptRepository(Protocol):
    """External sign-ins started and not finished yet, keyed by the hash of the browser binding."""

    async def add(self, attempt: SignInAttempt, *, expired_before: datetime) -> None:
        """Store a new attempt, first removing the attempts started before ``expired_before``.

        Args:
            attempt: The attempt.
            expired_before: Attempts started before this are too old to finish.
        """
        ...

    async def take(self, binding_hash: str) -> SignInAttempt | None:
        """Remove and return the attempt of this browser binding, in one atomic step.

        Of two concurrent calls (a replayed callback, another process), at most one gets it.

        Args:
            binding_hash: The hash of the browser's binding value.

        Returns:
            The attempt, or ``None`` when there is none (never started, or already taken).
        """
        ...


type RecomputeRoles = Callable[
    [RoleSnapshot],
    Mapping[AccountId, Role],
]
"""Given the proposed stored rules, accounts and memberships in one write turn, return the
roles to apply or raise to reject the whole edit. The decision must perform no I/O."""


class RoleRuleRepository(Protocol):
    """The role rules admins added (the configuration file's are not stored)."""

    async def stored(self) -> list[RoleRule]:
        """Return every stored rule, oldest first.

        Returns:
            The rules.
        """
        ...

    async def add(self, rule: RoleRule, *, recompute: RecomputeRoles | None) -> bool:
        """Store a rule, unless the same source and grant are stored for its provider already.

        Args:
            rule: The rule.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            ``True`` when stored; ``False`` for a duplicate (nothing is stored).

        Raises:
            NotAnOperatorError: The editor lost admin access before the write.
            LastOperatorError: The edit would leave no enabled admin.
        """
        ...

    async def remove(self, rule_id: str, *, recompute: RecomputeRoles | None) -> RoleRule | None:
        """Remove a rule.

        Args:
            rule_id: Its ID.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            The rule removed, or ``None`` when none has that ID.

        Raises:
            NotAnOperatorError: The editor lost admin access before the write.
            LastOperatorError: The edit would leave no enabled admin.
        """
        ...
