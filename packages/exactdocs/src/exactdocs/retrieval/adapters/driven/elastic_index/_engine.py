"""One cluster's client, as both engines' modules wrap it."""

from collections.abc import Collection, Mapping
from typing import Protocol

from exactdocs.retrieval.adapters.driven.elastic_index._answer import Answer


class Engine(Protocol):
    """One cluster's client, as both engines' modules wrap it: a request in, its JSON out."""

    async def request(
        self,
        method: str,
        path: str,
        *,
        body: object = None,
        params: Mapping[str, str] | None = None,
        ndjson: bool = False,
        allow: Collection[int] = (),
    ) -> Answer:
        """Send one request.

        Args:
            method: ``GET``, ``PUT``, ``POST``, ``DELETE`` or ``HEAD``.
            path: The path, from ``/``.
            body: A JSON body, or newline-delimited JSON text when ``ndjson``.
            params: The query string.
            ndjson: The body is ``_bulk`` text.
            allow: Error statuses answered instead of raised (``404``...).

        Returns:
            The status and the JSON answer.

        Raises:
            IndexBackendUnavailableError: The cluster could not be reached, or answered with an
                error status not in ``allow``.
        """
        ...

    async def close(self) -> None:
        """Close the client's connections."""
        ...
