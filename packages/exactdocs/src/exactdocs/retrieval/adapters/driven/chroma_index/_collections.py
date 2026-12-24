"""The client and the collections: finding, making and checking a space's, one call at a time."""

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

from chromadb.api.client import Client
from chromadb.api.models.Collection import Collection as ChromaCollection
from chromadb.errors import NotFoundError

from exactdocs.retrieval.adapters.driven.chroma_index._client import Connect
from exactdocs.retrieval.adapters.driven.chroma_index._errors import failure_reason
from exactdocs.retrieval.adapters.driven.chroma_index._gone import GoneError
from exactdocs.retrieval.adapters.driven.chroma_index._schema import space_name
from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_BACKEND,
    CHROMA_DEFAULT_COLLECTION,
    CHROMA_DEFAULT_TIMEOUT_SECONDS,
    CHROMA_DIMENSIONS_KEY,
    CHROMA_MODEL_KEY,
    CHROMA_READ_PAGE,
    CHROMA_SPACE_SUFFIX,
    CHROMA_WRITE_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class ChromaCollections:
    """The open client of ``ChromaVectorBackend``, and the collections it holds the spaces in."""

    connect: Connect
    """Makes the client ``open()`` uses until ``close()``."""
    collection: str = CHROMA_DEFAULT_COLLECTION
    """The prefix of every collection: a space's is ``<collection>_space<id>``."""
    timeout: float = CHROMA_DEFAULT_TIMEOUT_SECONDS
    """Seconds one call to Chroma may take."""
    secret: str | None = field(default=None, repr=False)
    """The token, only to keep it out of error messages."""
    name: str = CHROMA_BACKEND
    """The registered name."""
    _client: Client | None = field(default=None, init=False, repr=False)
    """The open client; ``None`` before ``open()`` and after ``close()``."""
    _batch: int = field(default=CHROMA_WRITE_BATCH, init=False, repr=False)
    """Records per upsert: ``CHROMA_WRITE_BATCH`` or the server's maximum, if smaller."""
    _known: dict[str, ChromaCollection] = field(default_factory=dict, init=False, repr=False)
    """The collections seen to exist (and checked), in this process, by name."""

    def _name(self, space_id: EmbeddingSpaceId) -> str:
        """Name a space's collection.

        Args:
            space_id: The space.

        Returns:
            ``<collection>_space<id>``.
        """
        return f"{self.collection}{CHROMA_SPACE_SUFFIX}{space_id}"

    def _open(self) -> Client:
        """Return the open client.

        Returns:
            The client.

        Raises:
            IndexBackendUnavailableError: ``open()`` was not called (or ``close()`` was).
        """
        if self._client is None:
            raise IndexBackendUnavailableError(self.name, "not connected")
        return self._client

    async def _collection(
        self, space_id: EmbeddingSpaceId, *, check: EmbeddingSpace | None = None
    ) -> ChromaCollection | None:
        """Find a space's collection, without creating it.

        Args:
            space_id: The space.
            check: The space, to check the collection against.

        Returns:
            The collection; ``None`` when it does not exist.
        """
        return await self._collection_named(self._name(space_id), check)

    async def _created(self, create: EmbeddingSpace) -> ChromaCollection:
        """Find a space's collection, or create it.

        Args:
            create: The space.

        Returns:
            The collection.
        """
        name = self._name(create.id)
        if (found := self._known.get(name)) is not None:
            return found
        client = self._open()
        metadata = {
            CHROMA_DIMENSIONS_KEY: create.spec.dimensions,
            CHROMA_MODEL_KEY: f"{create.spec.profile_kind}:{create.spec.model}",
        }
        configuration = {"hnsw": {"space": space_name(create.spec.metric)}}
        found = await self._call(
            lambda: client.get_or_create_collection(
                name,
                configuration=cast("Any", configuration),
                metadata=metadata,
                embedding_function=None,
            )
        )
        self._check(found, create)
        self._known[name] = found
        return found

    async def _collection_named(
        self, name: str, check: EmbeddingSpace | None = None
    ) -> ChromaCollection | None:
        """Find a collection by name, without creating it.

        Args:
            name: The collection.
            check: The space, to check it against; otherwise only that ExactDocs made it.

        Returns:
            The collection, or ``None`` when it does not exist.
        """
        found = self._known.get(name)
        if found is None:
            client = self._open()
            try:
                found = await self._call(
                    lambda: client.get_collection(name, embedding_function=None)
                )
            except GoneError:
                return None
        self._check(found, check)
        self._known[name] = found
        return found

    def _check(self, collection: ChromaCollection, space: EmbeddingSpace | None) -> None:
        """Refuse a collection ExactDocs did not make for this space.

        Args:
            collection: The collection of the space's name.
            space: The space, when known: its dimensions and cosine distance must match.

        Raises:
            IndexBackendUnavailableError: It has no or other dimensions, or another distance.
        """
        dimensions = (collection.metadata or {}).get(CHROMA_DIMENSIONS_KEY)
        if dimensions is None:
            reason = (
                f"the collection {collection.name!r} was not made by ExactDocs: give this "
                "instance another `collection` prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)
        if space is None:
            return
        configuration = collection.configuration_json or {}
        distances = {
            (configuration.get(index) or {}).get("space") for index in ("hnsw", "spann")
        } - {None}
        if dimensions != space.spec.dimensions or (
            distances and space_name(space.spec.metric) not in distances
        ):
            reason = (
                f"the collection {collection.name!r} holds vectors of {dimensions} dimensions "
                f"({', '.join(sorted(map(str, distances))) or 'unknown distance'}), not "
                f"{space.spec.dimensions} ({space_name(space.spec.metric)}): another "
                "instance's? Give this one another `collection` prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)

    async def _collection_names(self) -> list[str]:
        """List this instance's collections, a page at a time.

        Returns:
            The names of the collections ``<collection>_space<id>`` that ExactDocs made (another
            one of such a name is left alone).
        """
        client = self._open()
        own = re.compile(rf"{re.escape(self.collection + CHROMA_SPACE_SUFFIX)}\d+")
        names: list[str] = []
        offset = 0
        while True:
            page = await self._call(
                lambda o=offset: client.list_collections(limit=CHROMA_READ_PAGE, offset=o)
            )
            names += [
                c.name
                for c in page
                if own.fullmatch(c.name) and CHROMA_DIMENSIONS_KEY in (c.metadata or {})
            ]
            if len(page) < CHROMA_READ_PAGE:
                return names
            offset += CHROMA_READ_PAGE

    async def _call[T](self, work: Callable[[], T]) -> T:
        """Run one client call in a worker thread, within the timeout.

        Args:
            work: The call.

        Returns:
            What it returned.

        Raises:
            GoneError: Chroma answered that the collection does not exist.
            IndexBackendUnavailableError: Chroma did not answer in time, or failed.
        """
        try:
            async with asyncio.timeout(self.timeout):
                return await asyncio.to_thread(work)
        except NotFoundError as error:
            raise GoneError from error
        except TimeoutError as error:
            reason = f"no answer within {self.timeout:g} s"
            raise IndexBackendUnavailableError(self.name, reason) from error
        except IndexBackendUnavailableError:
            raise
        except Exception as error:  # the client raises plain exceptions for transport errors
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.secret)
            ) from error
