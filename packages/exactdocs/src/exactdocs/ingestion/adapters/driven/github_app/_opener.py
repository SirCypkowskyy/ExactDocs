"""``GitHubAppOpener``: a reader for an app, from its key and its GitHub's address."""

from collections.abc import Callable
from dataclasses import dataclass, field

import httpx2

from exactdocs.ingestion.adapters.driven.github_app._api import GitHubAppApi
from exactdocs.ingestion.adapters.driven.github_app._keys import read_private_key
from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppOpener:
    """Builds the reader of any app over one HTTP client; opens no connection by itself."""

    client: httpx2.AsyncClient = field(repr=False)
    """Sends the requests, through the instance's proxy."""
    api_url_of: Callable[[str], str]
    """Where the API of a GitHub is, given the address of its repositories."""
    clock: Clock
    """The current time."""

    def open(
        self, *, base_url: str, client_id: str, key: str, api_url: str | None = None
    ) -> GitHubAppReader:
        """Build the reader of one app; ``ValueError`` for a key it cannot use.

        Args:
            base_url: The GitHub the app is on, without a trailing slash.
            client_id: The app's client ID.
            key: The text of its ``.pem`` file.
            api_url: The API's address when it is not where GitHub puts it.

        Returns:
            The reader.
        """
        return GitHubAppReader(
            api=GitHubAppApi(
                client=self.client,
                api_url=api_url or self.api_url_of(base_url),
                client_id=client_id,
                key=read_private_key(key),
                clock=self.clock,
            ),
            base_url=base_url,
        )
