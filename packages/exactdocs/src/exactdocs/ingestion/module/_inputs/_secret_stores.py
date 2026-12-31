"""Where a library's secrets are kept, and what reads its repository without one."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import (
    CredentialVault,
    GitHubApp,
    GitHubAppRegistrar,
    GitHubAppStore,
    WebhookDeliveries,
    WebhookSecrets,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SecretStores:
    """The adapters of credentials and webhooks ``IngestionModule.build`` takes."""

    vault: CredentialVault | None = None
    """Where credentials are kept; None: only public repositories work."""
    github_app: GitHubApp | None = None
    """Reads repositories as the instance's GitHub App; None: that kind is refused."""
    github_app_store: GitHubAppStore | None = None
    """Where the app an admin connects is kept; None: none can be connected."""
    github_app_registrar: GitHubAppRegistrar | None = None
    """Gets to know an app before it is stored; None: none can be connected."""
    webhooks: WebhookSecrets | None = None
    """Where webhook secrets are kept; None: no library can have one."""
    deliveries: WebhookDeliveries | None = None
    """Where deliveries are remembered; None: none is."""
