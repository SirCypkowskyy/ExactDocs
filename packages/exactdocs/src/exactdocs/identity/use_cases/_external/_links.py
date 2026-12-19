"""The identities of providers linked to an account, their icons, and unlinking."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.identity.constants import ACCESS_DISPLAY_NAME, ACCESS_PROVIDER
from exactdocs.identity.dtos import (
    AccountProvider,
    AccountProviders,
    AccountSummary,
    ProviderIconFile,
    SignInProviderSummary,
)
from exactdocs.identity.errors import (
    LastSignInMethodError,
    NoProviderIconError,
    NotSignedInError,
    ProviderNotLinkedError,
    UnknownSignInProviderError,
)
from exactdocs.identity.models import Account, AccountId, ExternalIdentity, SignInPolicy
from exactdocs.identity.ports.driven import AccountRepository, ExternalIdentityRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class GetProviderIconUseCase:
    """Implements ``ports.driving.GetProviderIcon``."""

    policies: Mapping[str, SignInPolicy]
    """The configured providers' policies, by name (with their icons)."""

    async def __call__(self, provider: str) -> ProviderIconFile:
        """Return the provider's own icon.

        Args:
            provider: The provider's name.

        Returns:
            The icon's type, bytes and version.

        Raises:
            UnknownSignInProviderError: No provider of this name is configured.
            NoProviderIconError: The provider has no icon of its own.
        """
        policy = self.policies.get(provider)
        if policy is None:
            raise UnknownSignInProviderError
        if policy.icon_file is None:
            raise NoProviderIconError
        icon = policy.icon_file
        return ProviderIconFile.model_validate(
            {"media_type": icon.media_type, "content": icon.content, "version": icon.version}
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListAccountProvidersUseCase:
    """Implements ``ports.driving.ListAccountProviders``."""

    policies: Mapping[str, SignInPolicy]
    """The configured providers' policies, by name, in configuration order."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The identities linked to accounts."""

    async def __call__(self, account: AccountSummary) -> AccountProviders:
        """List the configured providers with the account's identities, then the others it has.

        Args:
            account: The signed-in account.

        Returns:
            Whether it has a password, and its providers.

        Raises:
            NotSignedInError: The account no longer exists.
        """
        stored = await self.accounts.get_by_id(AccountId(account.id))
        if stored is None:
            raise NotSignedInError
        return await _account_providers(self.policies, self.externals, stored)


async def _account_providers(
    policies: Mapping[str, SignInPolicy], externals: ExternalIdentityRepository, account: Account
) -> AccountProviders:
    """Describe an account's ways to sign in, for its Account settings.

    Args:
        policies: The configured providers' policies, by name, in configuration order.
        externals: The identities linked to accounts.
        account: The account.

    Returns:
        Whether it has a password, every configured provider with the account's identity of it
        (if any), then the account's identities of providers no longer configured.
    """
    links = {link.provider: link for link in await externals.list_for_account(account.id)}
    shown = []
    for name, policy in policies.items():
        summary = SignInProviderSummary.from_model(policy).model_dump()
        shown.append(_account_provider(summary, links.pop(name, None), configured=True))
    for name, link in sorted(links.items()):
        summary = {
            "name": name,
            "display_name": ACCESS_DISPLAY_NAME if name == ACCESS_PROVIDER else name,
        }
        shown.append(_account_provider(summary, link, configured=False))
    return AccountProviders(has_password=not account.is_external, providers=shown)


def _account_provider(
    summary: Mapping[str, object], link: ExternalIdentity | None, *, configured: bool
) -> AccountProvider:
    """Describe one provider for an account's settings.

    Args:
        summary: The provider as the sign-in page shows it (name, display name, icon).
        link: The account's identity of it, if any.
        configured: Whether the provider is configured (else only its link is left).

    Returns:
        The provider, linked or not, and what may be done with it.
    """
    return AccountProvider.model_validate(
        {
            **summary,
            "configured": configured,
            "linked": link is not None,
            "origin": link is not None and link.is_origin,
            "linked_at": None if link is None else link.linked_at,
            "last_signed_in_at": None if link is None else link.signed_in_at,
            "can_link": configured and link is None,
            "can_unlink": link is not None and _may_unlink(link),
        }
    )


def _may_unlink(link: ExternalIdentity) -> bool:
    """Whether an identity may be unlinked without taking the account's way in with it.

    Only an account without a password has an origin (the identity it was created through): it
    signs in through it and follows it (its role, groups and access), so the origin stays,
    whatever else is linked. Any identity linked from Account settings may go: the password, or
    the origin, stays.

    Args:
        link: The identity to unlink.

    Returns:
        ``True`` unless it is the account's origin.
    """
    return not link.is_origin


@dataclass(frozen=True, slots=True, kw_only=True)
class UnlinkProviderUseCase:
    """Implements ``ports.driving.UnlinkProvider``.

    Unlinking only removes the identity: the sessions it signed in stay (the account's owner is
    the one unlinking, and the account itself is unchanged).
    """

    policies: Mapping[str, SignInPolicy]
    """The configured providers' policies, by name, in configuration order."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The identities linked to accounts."""

    async def __call__(self, account: AccountSummary, provider: str) -> AccountProviders:
        """Unlink the account's identity of the provider, unless it is the account's way in.

        Args:
            account: The signed-in account.
            provider: The provider's name.

        Returns:
            The account's providers afterwards.

        Raises:
            NotSignedInError: The account no longer exists.
            ProviderNotLinkedError: The account has no identity of the provider.
            LastSignInMethodError: Unlinking it would leave the account no way to sign in.
        """
        stored = await self.accounts.get_by_id(AccountId(account.id))
        if stored is None:
            raise NotSignedInError
        links = await self.externals.list_for_account(stored.id)
        link = next((link for link in links if link.provider == provider), None)
        if link is None:
            raise ProviderNotLinkedError
        if not _may_unlink(link):
            raise LastSignInMethodError
        if not await self.externals.unlink(stored.id, provider):
            raise ProviderNotLinkedError  # unlinked meanwhile
        logger.info("an identity of %s was unlinked from an account", provider)
        return await _account_providers(self.policies, self.externals, stored)
