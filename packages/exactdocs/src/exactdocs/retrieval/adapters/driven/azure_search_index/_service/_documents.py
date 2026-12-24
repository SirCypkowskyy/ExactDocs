"""The clients of one backend, and what both backends do with them."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceExistsError, ResourceNotFoundError
from azure.core.pipeline.transport import AsyncHttpTransport
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes.aio import SearchIndexClient

from exactdocs.retrieval.adapters.driven.azure_search_index._errors import (
    failure_reason,
    short_message,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._filters import (
    any_of,
    literal,
    lucene_query,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._log import logger
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.adapters.driven.azure_search_index._schema import (
    index_definition,
    index_mismatch,
    semantic_mismatch,
    with_semantic,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service._answer import Answer
from exactdocs.retrieval.adapters.driven.azure_search_index._service._connection import Connection
from exactdocs.retrieval.adapters.driven.azure_search_index._service._credentials import (
    Credential,
    ThreadedCredential,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service._query import Query
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_BACKEND,
    AZURE_SEARCH_FACETS,
    AZURE_SEARCH_KEY_FIELD,
    AZURE_SEARCH_PAGE,
    AZURE_SEARCH_POLL_SECONDS,
    AZURE_SEARCH_RETRIES,
    AZURE_SEARCH_SCORING_PROFILE,
    AZURE_SEARCH_SEMANTIC_ERRORS,
    AZURE_SEARCH_TEXT_FIELDS,
    AZURE_SEARCH_WRITE_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import HeldVersion


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its clients
class Service:
    """The clients of one backend and what both backends do with them."""

    connection: Connection
    """How to reach the service."""
    name: str = AZURE_SEARCH_BACKEND
    """The registered name, for messages."""
    _indexes: SearchIndexClient | None = field(default=None, init=False)
    """The index client, from ``open`` to ``close``."""
    _credential: Credential | None = field(default=None, init=False, repr=False)
    """The credential, from ``open`` to ``close``."""
    _transport: AsyncHttpTransport | None = field(default=None, init=False, repr=False)
    """The HTTP transport every client shares."""
    _clients: dict[str, SearchClient] = field(default_factory=dict, init=False)
    """One document client per index used."""
    _ready: set[str] = field(default_factory=set, init=False)
    """The indexes this process made sure exist with ExactDocs' schema."""

    def open(self) -> None:
        """Make the credential, the transport and the index client (no request yet)."""
        connection = self.connection
        self._credential = connection.credential()
        self._transport = connection.transport()
        self._indexes = SearchIndexClient(
            connection.endpoint, self._credential, **self._client_options()
        )

    async def close(self) -> None:
        """Release the clients, the credential and the transport."""
        clients = [*self._clients.values(), *([self._indexes] if self._indexes else [])]
        self._clients.clear()
        self._ready.clear()
        self._indexes = None
        for client in clients:
            await client.close()
        credential, self._credential = self._credential, None
        if isinstance(credential, ThreadedCredential):
            await credential.close()
        transport, self._transport = self._transport, None
        if transport is not None:
            await transport.__aexit__(None, None, None)  # its close is sync on some transports

    def _client_options(self) -> Document:
        """Return the keywords every client is made with.

        Returns:
            The shared transport, the retries, and the audience when one is set.
        """
        options: Document = {"transport": self._transport, "retry_total": AZURE_SEARCH_RETRIES}
        if self.connection.proxy is not None:
            # Keyed by the service's origin: nothing else this pipeline reaches uses it.
            options["proxies"] = {_origin(self.connection.endpoint): self.connection.proxy}
        if self.connection.audience:
            options["audience"] = self.connection.audience
        return options

    @property
    def indexes(self) -> SearchIndexClient:
        """The index client.

        Raises:
            IndexBackendUnavailableError: The backend was not opened.
        """
        if self._indexes is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        return self._indexes

    def documents(self, index: str) -> SearchClient:
        """Return the document client of an index.

        Args:
            index: The index.

        Returns:
            Its client, made on first use.

        Raises:
            IndexBackendUnavailableError: The backend was not opened.
        """
        if self._credential is None:
            raise IndexBackendUnavailableError(self.name, "not opened")
        client = self._clients.get(index)
        if client is None:
            client = SearchClient(
                endpoint=self.connection.endpoint,
                index_name=index,
                credential=self._credential,
                **self._client_options(),
            )
            self._clients[index] = client
        return client

    async def call[T](self, call: Awaitable[T]) -> T:
        """Await a client call, turning its failures into the port's error.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            IndexBackendUnavailableError: The service did not answer or refused it.
        """
        try:
            return await call
        except AzureError as error:
            reason = failure_reason(error, self.connection.hidden)
            raise IndexBackendUnavailableError(self.name, reason) from error

    async def ensure(self, index: str, dimensions: int | None, semantic: str | None = None) -> None:
        """Create the index when it is missing; refuse one with another schema.

        With ``semantic``, an existing index without the semantic configuration (or its
        plain-text fields) gets them added in place: Azure adds fields and semantic
        configurations without a rebuild, but the documents written before carry no plain text
        until ``exactdocs index rebuild`` writes them again (a warning says so).

        Args:
            index: The index.
            dimensions: A space's dimensions; ``None`` for the search index.
            semantic: A space's semantic configuration (``semantic_configuration``), if any.

        Raises:
            IndexBackendUnavailableError: The index exists with another schema (a semantic
                configuration of that name over other fields included), or the service did not
                answer.
        """
        if index in self._ready:
            return
        wanted = index_definition(index, dimensions, semantic)
        found = await self._definition_of(index)
        if found is None:
            try:
                await self.indexes.create_index(wanted)
            except ResourceExistsError:  # made meanwhile by another process: check it
                found = await self._definition_of(index)
            except AzureError as error:
                reason = failure_reason(error, self.connection.hidden)
                raise IndexBackendUnavailableError(self.name, reason) from error
        problem = (
            None if found is None else index_mismatch(index_definition(index, dimensions), found)
        )
        if found is not None and semantic is not None:
            problem = problem or semantic_mismatch(semantic, found)
        if problem:
            message = (
                f"the index {index!r} does not have ExactDocs' schema ({problem}): delete it, "
                "or set another index, then run `exactdocs index rebuild`"
            )
            raise IndexBackendUnavailableError(self.name, message)
        if found is not None and semantic is not None:
            await self._add_semantic(index, semantic, found)
        self._ready.add(index)

    async def _add_semantic(self, index: str, semantic: str, found: Document) -> None:
        """Add the semantic configuration and its fields to an existing index that lacks them.

        Args:
            index: The index.
            semantic: The ``semantic_configuration`` option.
            found: The index's definition, which serves otherwise.
        """
        updated = with_semantic(semantic, found)
        if updated is None:
            return
        await self.call(
            self.indexes.create_or_update_index(
                updated, match_condition=MatchConditions.IfNotModified
            )
        )
        logger.warning(
            "%s: added the semantic configuration %r to the index %r; run `exactdocs index "
            "rebuild` so the documents written before carry the text the semantic ranker reads",
            self.name,
            semantic,
            index,
        )

    async def _definition_of(self, index: str) -> Document | None:
        """Read an index's definition.

        Args:
            index: The index.

        Returns:
            Its definition (REST shape), or ``None`` when there is no such index.
        """

        async def get() -> Document | None:
            """Ask for it.

            Returns:
                The definition, or ``None``.
            """
            try:
                return (await self.indexes.get_index(index)).as_dict()
            except ResourceNotFoundError:
                return None

        return await self.call(get())

    async def drop(self, index: str) -> None:
        """Delete an index; a no-op when there is none.

        Args:
            index: The index.
        """
        self._ready.discard(index)  # its client stays: closing one closes the shared transport
        await self.call(self.indexes.delete_index(index))

    async def index_names(self) -> list[str]:
        """Return the names of every index of the service.

        Returns:
            The names.
        """

        async def names() -> list[str]:
            """List them.

            Returns:
                The names.
            """
            return [name async for name in self.indexes.list_index_names()]

        return await self.call(names())

    async def search(self, index: str, query: Query) -> Answer:
        """Run a search on an index.

        Args:
            index: The index.
            query: The request.

        Returns:
            The results, facets and count; nothing when there is no such index.
        """
        words = lucene_query(query.terms)

        async def run() -> Answer:
            """Search and read every result.

            Returns:
                What the search returned.
            """
            try:
                results = await self.documents(index).search(
                    search_text=words,
                    query_type="full" if words else None,
                    search_mode="any" if words else None,
                    search_fields=list(AZURE_SEARCH_TEXT_FIELDS) if words else None,
                    scoring_profile=AZURE_SEARCH_SCORING_PROFILE if words else None,
                    # The same entry in two versions scores the same, wherever its shard is.
                    scoring_statistics="global" if words else None,
                    filter=query.where,
                    vector_queries=list(query.vectors) or None,
                    vector_filter_mode="preFilter" if query.vectors else None,
                    order_by=list(query.order_by) or None,
                    select=list(query.select),
                    top=query.top,
                    facets=list(query.facets) or None,
                    include_total_count=query.total or None,
                    # The ranker reads the query's plain text; the words above stay full Lucene.
                    semantic_configuration_name=query.semantic,
                    semantic_query=query.semantic_query if query.semantic else None,
                    semantic_error_mode=AZURE_SEARCH_SEMANTIC_ERRORS if query.semantic else None,
                )
                rows = [dict(row) async for row in results]
                facets = await results.get_facets() if query.facets else None
                count = await results.get_count() if query.total else None
            except ResourceNotFoundError:
                return Answer(rows=[], facets={}, count=0)
            return Answer(rows=rows, facets=dict(facets or {}), count=int(count or 0))

        return await self.call(run())

    async def count(self, index: str, where: str) -> int:
        """Count an index's documents that pass a filter.

        Args:
            index: The index.
            where: The OData filter.

        Returns:
            How many; 0 when there is no such index.
        """
        return (await self.search(index, Query(where=where, total=True))).count

    async def facets(self, index: str, facet: str, query: Query) -> list[tuple[str, int]]:
        """Count the matching documents of an index by the values of a field.

        Args:
            index: The index.
            facet: The facet expression (``<field>,count:<n>``).
            query: The search (the filter, the words).

        Returns:
            Each value and its count; zeros left out.
        """
        answer = await self.search(index, replace(query, facets=(facet,), top=0))
        values = answer.facets.get(facet.partition(",")[0]) or []
        return [(str(v["value"]), int(v["count"])) for v in values if v.get("count")]

    async def held(self, index: str, library: str | None) -> list[HeldVersion]:
        """List the versions an index holds, and how many entries each.

        Args:
            index: The index.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.
        """
        if library is None:
            counted = await self.facets(index, f"library,count:{AZURE_SEARCH_FACETS}", Query())
            libraries = [name for name, _ in counted]
        else:
            libraries = [library]
        held = [
            HeldVersion(manifest_id=manifest_id, library=name, entries=entries)
            for name in libraries
            for manifest_id, entries in await self.facets(
                index,
                f"manifest_id,count:{AZURE_SEARCH_FACETS}",
                Query(where=f"library eq {literal(name)}"),
            )
        ]
        return sorted(held, key=lambda h: h.manifest_id)

    async def until(self, done: Callable[[], Awaitable[bool]], what: str) -> None:
        """Wait until ``done`` says so, looking less and less often, up to ``index_timeout``.

        Args:
            done: Tells whether the wait is over.
            what: What is waited for, for the error.

        Raises:
            IndexBackendUnavailableError: It did not happen in time.
        """
        deadline = time.monotonic() + self.connection.index_timeout
        pause, longest = AZURE_SEARCH_POLL_SECONDS
        while not await done():
            if time.monotonic() >= deadline:
                timeout = self.connection.index_timeout
                message = f"{what} did not catch up within {timeout:g} s"
                raise IndexBackendUnavailableError(self.name, message)
            await asyncio.sleep(pause)
            pause = min(pause * 2, longest)

    async def write(self, index: str, documents: Sequence[Document], write_id: str) -> None:
        """Add or replace documents (by key), then wait until the index counts them all.

        Args:
            index: The index.
            documents: The documents, each marked with ``write_id``.
            write_id: Their mark.

        Raises:
            IndexBackendUnavailableError: The service refused some, or did not answer.
        """
        client = self.documents(index)
        for start in range(0, len(documents), AZURE_SEARCH_WRITE_BATCH):
            batch = list(documents[start : start + AZURE_SEARCH_WRITE_BATCH])
            try:
                results = await self.call(client.upload_documents(batch))
            except IndexBackendUnavailableError as error:
                if isinstance(error.__cause__, ResourceNotFoundError):
                    self._ready.discard(index)  # dropped behind ExactDocs' back: made again
                raise
            failed = [r for r in results if not r.succeeded]
            if failed:
                first = failed[0]
                message = (
                    f"{len(failed)} of {len(batch)} documents were refused (HTTP "
                    f"{first.status_code}: {short_message(first.error_message or '', ())})"
                )
                raise IndexBackendUnavailableError(self.name, message)
        marked = f"write_id eq {literal(write_id)}"

        async def counted() -> bool:
            """Tell whether the index counts every document written.

            Returns:
                True when it does.
            """
            return await self.count(index, marked) >= len(documents)

        await self.until(counted, f"the index {index!r}")

    async def delete_keys(self, index: str, keys: Collection[str]) -> None:
        """Delete documents by key, then wait until the index counts none of them.

        Args:
            index: The index; a missing one has nothing to delete.
            keys: The keys.

        Raises:
            IndexBackendUnavailableError: The service did not delete them.
        """
        keys = list(dict.fromkeys(keys))
        for start in range(0, len(keys), AZURE_SEARCH_PAGE):
            batch = keys[start : start + AZURE_SEARCH_PAGE]
            try:
                await self.call(
                    self.documents(index).delete_documents(
                        [{AZURE_SEARCH_KEY_FIELD: key} for key in batch]
                    )
                )
            except IndexBackendUnavailableError as error:
                if isinstance(error.__cause__, ResourceNotFoundError):
                    return
                raise
            gone = any_of(AZURE_SEARCH_KEY_FIELD, batch)

            async def deleted(gone: str = gone) -> bool:
                """Tell whether the index counts none of them.

                Args:
                    gone: The filter of the deleted keys.

                Returns:
                    True when it counts none.
                """
                return await self.count(index, gone) == 0

            await self.until(deleted, f"the index {index!r}")

    async def delete_where(self, index: str, where: str) -> None:
        """Delete every document of an index that passes a filter, a page of keys at a time.

        Args:
            index: The index; a missing one has nothing to delete.
            where: The OData filter.
        """
        while True:
            page = Query(where=where, select=(AZURE_SEARCH_KEY_FIELD,), top=AZURE_SEARCH_PAGE)
            rows = (await self.search(index, page)).rows
            if not rows:
                return
            await self.delete_keys(index, [str(row[AZURE_SEARCH_KEY_FIELD]) for row in rows])


def _origin(url: str) -> str:
    """The ``scheme://host[:port]`` of a URL, the key of a per-host proxy in ``requests``.

    Args:
        url: The URL.

    Returns:
        Its origin.
    """
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"
