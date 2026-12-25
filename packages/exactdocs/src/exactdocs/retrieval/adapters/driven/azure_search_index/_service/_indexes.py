"""The indexes of the service: made when missing, checked, updated and deleted."""

from dataclasses import dataclass

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceExistsError, ResourceNotFoundError

from exactdocs.retrieval.adapters.driven.azure_search_index._errors import (
    failure_reason,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._log import logger
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.adapters.driven.azure_search_index._schema import (
    index_definition,
    index_mismatch,
    semantic_mismatch,
    with_semantic,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service._clients import ServiceClients
from exactdocs.retrieval.errors import IndexBackendUnavailableError


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its clients
class ServiceIndexes(ServiceClients):
    """What ``Service`` does with the indexes themselves."""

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
