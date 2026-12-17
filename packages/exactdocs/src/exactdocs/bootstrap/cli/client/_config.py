"""Resolve credentials for the selected server only."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Self

from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.cli.client._settings import config_path, read_stored, resolve_url
from exactdocs.bootstrap.cli.client._url import normalize_url
from exactdocs.bootstrap.cli.constants import (
    TOKEN_VARIABLE,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ClientConfig:
    """The server to talk to and the API token to do it with (never shown in a repr)."""

    url: str
    """The server's normalized URL."""
    token: str = field(repr=False)
    """The API token; kept out of ``repr``."""

    @classmethod
    def resolve(
        cls,
        *,
        url: str | None = None,
        token: str | None = None,
        env: Mapping[str, str] = os.environ,
    ) -> Self:
        """Combine flags, environment and the config file; raise ``ClientError`` if incomplete.

        A token from the config file is only used for the server it was issued by: pairing it
        with a different URL (a flag or the environment) would hand it to the wrong host.

        Args:
            url: The ``--url`` flag, if given.
            token: The ``--token`` flag, if given.
            env: The environment, for ``EXACTDOCS_URL``, ``EXACTDOCS_TOKEN`` and the config file.

        Returns:
            The server and its token.

        Raises:
            ClientError: No token is known for the chosen server.
        """
        chosen_url = resolve_url(url=url, env=env)
        stored = read_stored(config_path(env))
        chosen_token = token or env.get(TOKEN_VARIABLE)
        if not chosen_token and stored.get("url") and normalize_url(stored["url"]) == chosen_url:
            chosen_token = stored.get("token")
        if not chosen_token:
            message = (
                f"not logged in to {chosen_url}; run `exactdocs login {chosen_url}` "
                "or set EXACTDOCS_TOKEN"
            )
            raise ClientError(message)
        return cls(url=chosen_url, token=chosen_token)
