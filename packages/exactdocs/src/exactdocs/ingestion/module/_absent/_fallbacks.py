"""The driven adapters several topics share, each one not given replaced by a stand-in."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._no_auto_syncs import NoAutoSyncs
from exactdocs.ingestion.module._absent._no_deliveries import NoDeliveries
from exactdocs.ingestion.module._absent._no_github_app import NoGitHubApp
from exactdocs.ingestion.module._absent._no_runner import NoRunner
from exactdocs.ingestion.module._absent._no_switch import NoSwitch
from exactdocs.ingestion.module._absent._no_webhooks import NoWebhooks
from exactdocs.ingestion.module._absent._stores._no_credentials import NoCredentials
from exactdocs.ingestion.module._absent._stores._no_known_libraries import NoKnownLibraries
from exactdocs.ingestion.module._absent._stores._no_library_sources import NoLibrarySources
from exactdocs.ingestion.ports.driven import (
    AutoSyncStore,
    CredentialVault,
    GitHubApp,
    JobRunner,
    KnownLibraries,
    LibraryLocks,
    LibrarySources,
    ScheduleSwitch,
    WebhookDeliveries,
    WebhookSecrets,
)
from exactdocs.ingestion.use_cases import TagLocks


@dataclass(frozen=True, slots=True, kw_only=True)
class Fallbacks:
    """The shared driven adapters, none missing: a stand-in that does nothing fills each gap."""

    sources: LibrarySources
    """Where a library's articles come from."""
    known_libraries: KnownLibraries
    """Lists the libraries."""
    vault: CredentialVault
    """Where credentials are kept."""
    github_app: GitHubApp
    """Reads repositories as the instance's GitHub App."""
    schedules: AutoSyncStore
    """Where the scheduled checks are kept."""
    switch: ScheduleSwitch
    """Turns the tick on or off."""
    runner: JobRunner
    """What runs queued jobs."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""
    deliveries: WebhookDeliveries
    """Where webhook deliveries are remembered."""
    library_locks: LibraryLocks
    """Order what changes one library: its settings, its credential and its removal."""

    @classmethod
    def build(
        cls,
        *,
        sources: LibrarySources | None,
        known_libraries: KnownLibraries | None,
        vault: CredentialVault | None,
        github_app: GitHubApp | None,
        auto_syncs: AutoSyncStore | None,
        schedule_switch: ScheduleSwitch | None,
        runner: JobRunner | None,
        webhooks: WebhookSecrets | None,
        deliveries: WebhookDeliveries | None,
        library_locks: LibraryLocks | None,
    ) -> Self:
        """Take the adapters given and a stand-in for each one that is not.

        Args:
            sources: Where a library's articles come from; None: no library is known.
            known_libraries: Lists the libraries; None: none is known.
            vault: Where credentials are kept; None: only public repositories work.
            github_app: Reads repositories as the GitHub App; None: there is no app.
            auto_syncs: Where the scheduled checks are kept; None: no library has one.
            schedule_switch: Turns the tick on or off; None: there is no tick.
            runner: What runs queued jobs; None: they wait for ``run_next_job``.
            webhooks: Where webhook secrets are kept; None: no library can have one.
            deliveries: Where deliveries are remembered; None: none is.
            library_locks: Order what changes one library; None: within this process only.

        Returns:
            The adapters, none missing.
        """
        return cls(
            sources=sources or NoLibrarySources(),
            known_libraries=known_libraries or NoKnownLibraries(),
            vault=vault or NoCredentials(),
            github_app=github_app or NoGitHubApp(),
            schedules=auto_syncs or NoAutoSyncs(),
            switch=schedule_switch or NoSwitch(),
            runner=runner or NoRunner(),
            webhooks=webhooks or NoWebhooks(),
            deliveries=deliveries or NoDeliveries(),
            library_locks=library_locks or TagLocks(),
        )
