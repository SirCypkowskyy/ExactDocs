"""Webhook secrets and deliveries, and the box that seals what is stored."""

from datetime import datetime
from typing import Protocol

from exactdocs.ingestion.models import (
    GitHubAppAccess,
    GitHubAppRegistration,
    GitHubAppSetup,
    StoredGitHubApps,
    Webhook,
    WebhookDelivery,
)


class SecretBox(Protocol):
    """Authenticated encryption of one short text with the instance's secret key."""

    def seal(self, plaintext: str) -> str:
        """Return the text encrypted, as printable characters.

        Args:
            plaintext: The text to seal.

        Returns:
            The sealed text.
        """
        ...

    def open(self, sealed: str) -> str:
        """Return the original text.

        Raises ``exactdocs_kernel.SealedTextUnreadableError`` when it cannot be read (another
        secret key or purpose sealed it, or it was altered); the vault reports that as
        ``CredentialsRequiredError``.

        Args:
            sealed: What ``seal`` returned.

        Returns:
            The plaintext.
        """
        ...


class GitHubAppRegistrar(Protocol):
    """Get to know an app before it is stored; raises the app's errors."""

    async def identify(self, *, base_url: str, client_id: str, key: str) -> GitHubAppRegistration:
        """Ask GitHub, with the key, which app it belongs to.

        Args:
            base_url: The GitHub the app is registered on.
            client_id: The app's client ID.
            key: The text of its ``.pem`` file.

        Returns:
            The app, which GitHub accepted.
        """
        ...

    async def redeem(self, *, base_url: str, code: str) -> GitHubAppRegistration:
        """Exchange the code of an app just created for its key; it works once.

        Raises ``GitHubAppSetupError`` when GitHub does not know the code (any more).

        Args:
            base_url: The GitHub the app was created on.
            code: The code GitHub sent the browser back with.

        Returns:
            The app.
        """
        ...

    async def is_organization(self, *, base_url: str, owner: str) -> bool | None:
        """Say whether an account is an organization's, which decides where its app is created.

        Args:
            base_url: The GitHub.
            owner: The account's name.

        Returns:
            False for a person's; None when GitHub does not say.
        """
        ...

    async def is_name_taken(self, *, base_url: str, name: str) -> bool:
        """Say whether an app of that name exists: names are unique on a GitHub.

        Args:
            base_url: The GitHub.
            name: The app's name.

        Returns:
            Whether one does; False when GitHub does not say.
        """
        ...


class GitHubAppStore(Protocol):
    """Where the apps connected in the web UI are kept (their keys sealed at rest)."""

    async def load(self) -> StoredGitHubApps:
        """Return every app; one that does not open is only named.

        Returns:
            The apps and their keys.
        """
        ...

    async def save(self, registration: GitHubAppRegistration) -> None:
        """Store the app, in place of what is stored for its client ID.

        Args:
            registration: The app and its key.
        """
        ...

    async def delete(self, client_id: str) -> None:
        """Forget an app (nothing happens when it is not stored).

        Args:
            client_id: The app's client ID.
        """
        ...

    async def add_setup(self, setup: GitHubAppSetup, *, expired_before: datetime) -> None:
        """Remember a creation under way, and forget the expired ones.

        Args:
            setup: The creation.
            expired_before: Those started before this are forgotten.
        """
        ...

    async def take_setup(self, state_hash: str) -> GitHubAppSetup | None:
        """Forget a creation and return it, atomically: of two takes, one gets it.

        Args:
            state_hash: The hash of its ``state``.

        Returns:
            The creation, or ``None`` when it is not known (any more).
        """
        ...


class AppTakeovers(Protocol):
    """Where a library's app is stored, once another one reads the library in its place."""

    async def take_over(self, access: GitHubAppAccess, now: GitHubAppAccess) -> None:
        """Store another app, or installation, for the libraries that are read with one.

        Nothing happens to a library whose credential was replaced or removed meanwhile.

        Args:
            access: What those libraries store.
            now: What reads their repository now.
        """
        ...


class WebhookSecrets(Protocol):
    """Where the libraries' webhook secrets are kept (sealed at rest, one per library)."""

    async def save(self, webhook: Webhook) -> None:
        """Store the library's webhook, replacing the one it had.

        Args:
            webhook: The library's webhook and its secret.
        """
        ...

    async def get(self, library: str) -> Webhook | None:
        """Return the library's webhook with its secret, or ``None`` when it has none.

        Raises ``WebhookSecretUnreadableError`` when one is stored but does not open (the
        instance's secret key is not the one it was sealed with).

        Args:
            library: The library ID.

        Returns:
            The webhook, or ``None``.
        """
        ...

    async def created_at(self, library: str) -> datetime | None:
        """Say when the library's webhook was created, without opening its secret.

        Args:
            library: The library ID.

        Returns:
            When it was created, or ``None`` when the library has none.
        """
        ...

    async def delete(self, library: str) -> None:
        """Forget the library's webhook (nothing happens when it has none).

        Args:
            library: The library ID.
        """
        ...


class WebhookDeliveries(Protocol):
    """The deliveries accepted lately, so a redelivery is answered ``duplicate``."""

    async def record(self, delivery: WebhookDelivery, *, prune_before: datetime) -> bool:
        """Remember the delivery unless it is known; say whether it was new.

        Atomic across processes (``INSERT ... ON CONFLICT DO NOTHING`` on PostgreSQL): of two
        concurrent records of one (library, provider, delivery ID), exactly one is new.
        Deliveries received before ``prune_before`` are forgotten in the same write.

        Args:
            delivery: The delivery.
            prune_before: Older deliveries are forgotten.

        Returns:
            True when it was not known.
        """
        ...

    async def forget(self, delivery: WebhookDelivery) -> None:
        """Forget the delivery, so the forge's retry of it is acted on.

        Args:
            delivery: The delivery whose job could not be queued.
        """
        ...

    async def delete_for(self, library: str) -> None:
        """Forget every delivery of the library.

        Args:
            library: The library ID.
        """
        ...
