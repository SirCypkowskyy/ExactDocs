"""The mode of a search across libraries, its vector ranking and its report."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.constants._modes import SEARCH_ALL
from exactdocs.retrieval.dtos import RetrievalOut, SearchAllQuery
from exactdocs.retrieval.errors import ModeNotAllowedError, UnavailableModeError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    FallbackReason,
    LibraryAi,
    ModeChoice,
    ModeSource,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.use_cases._across._nearest import Nearest
from exactdocs.retrieval.use_cases._across._vectors import (
    covered_manifests,
    cross_library_embedding_scopes,
    nearest_in,
)
from exactdocs.retrieval.use_cases._modes import ModePolicy, RetrievalModes
from exactdocs.retrieval.use_cases._pipelines import HybridPipeline


@dataclass(frozen=True, slots=True, kw_only=True)
class AcrossModes:
    """The modes of a search across libraries: which one runs, its vectors and its report.

    ``SearchAllLibrariesUseCase`` builds it from its ``modes``. The vector modes use the vector
    store and the query embedding of the ``hybrid`` pipeline; without one only ``bm25`` runs.
    """

    modes: RetrievalModes | None = None
    """The vector store and the embedding model the vector modes search with; without them only
    ``bm25`` runs."""

    def _hybrid(self) -> HybridPipeline | None:
        """Find the pipeline whose vector store and query embedding the vector modes use.

        Returns:
            The ``hybrid`` pipeline, or ``None`` when this build has none (no vector store).
        """
        found = None if self.modes is None else self.modes.pipelines.get(RetrievalMode.HYBRID)
        return found if isinstance(found, HybridPipeline) else None

    async def mode(self, asked: str | None, caller: str | None) -> RetrievalMode:
        """Check the mode a call asked for; without one, the account's own, else ``bm25``.

        Args:
            asked: The mode as the caller wrote it, if any.
            caller: The account searching, for its own default mode.

        Returns:
            The mode. The account's own mode counts only when it can search across libraries
            now and the account may use it; ``bm25`` answers otherwise, as it does with no mode.

        Raises:
            UnavailableModeError: The mode is unknown, cannot search across libraries
                (``hybrid_hyde``, ``agentic``), or cannot run now (no embedding model, or the
                vector store cannot load).
            ModeNotAllowedError: The account searching may not use the mode.
        """
        policy = ModePolicy() if self.modes is None else self.modes.policy
        own = await policy.own(caller) if asked is None else None
        if asked is None and own is None:
            return RetrievalMode.BM25
        hybrid = self._hybrid()
        configured = None if hybrid is None else await hybrid.runs.configured()
        store = hybrid is not None and await hybrid.vectors.available()
        vectors = configured is not None and store
        limit = await policy.allowed()
        across = [RetrievalMode.BM25, RetrievalMode.VECTOR, RetrievalMode.HYBRID]
        usable = [
            m
            for m in across
            if (vectors or not m.needs_vectors)
            and (limit is None or m in limit or m is RetrievalMode.BM25)
        ]
        available = [m.value for m in usable]
        if asked is None:
            return own if own is not None and own in usable else RetrievalMode.BM25
        try:
            mode = RetrievalMode(asked.strip().lower())
        except ValueError:
            raise UnavailableModeError(asked, available, []) from None
        if mode in usable:
            return mode
        if limit is not None and mode not in limit:
            raise ModeNotAllowedError(asked, available)
        if mode in across:
            missing = [ModelRole.EMBEDDING.value] if configured is None else []
            raise UnavailableModeError(asked, available, missing, vector_store=store)
        raise UnavailableModeError(asked, available, [])

    async def nearest(
        self,
        scope: Mapping[str, SearchableVersion],
        text: str,
        tag_filter: TagFilter,
        depth: int,
        *,
        mode: RetrievalMode,
        caller: str | None,
    ) -> Nearest:
        """Embed the query once and rank the covered versions' chunks by their vectors.

        Args:
            scope: The versions searched, by manifest.
            text: The query.
            tag_filter: Which chunks may be returned.
            depth: How many chunks at most.
            mode: The mode searching, which labels the embedding's span.
            caller: The account searching.

        Returns:
            The nearest chunks across the versions, or why the vectors cannot be used, and the
            libraries left out.
        """
        hybrid = self._hybrid()
        if hybrid is None:
            return Nearest(reason=FallbackReason.VECTOR_STORE_UNAVAILABLE)
        configured = await hybrid.runs.configured()
        if configured is None:
            return Nearest(reason=FallbackReason.EMBEDDING_UNAVAILABLE)
        space = await hybrid.runs.space(configured.target)
        covered, left_out = await covered_manifests(hybrid.runs, space, scope)
        if space is None or not covered:
            return Nearest(reason=FallbackReason.EMBEDDING_IN_PROGRESS, without=left_out)
        scopes = cross_library_embedding_scopes(caller)
        vector = await hybrid.vector_half.query_vector(
            space, text, mode=mode, scopes=scopes, search=SEARCH_ALL
        )
        if isinstance(vector, FallbackReason):
            return Nearest(reason=vector, without=left_out)
        found = await nearest_in(hybrid.vectors, space.id, covered, vector, tag_filter, depth)
        if isinstance(found, FallbackReason):
            return Nearest(reason=found, without=left_out)
        found.sort(key=lambda p: (p[1].distance, scope[p[0]].library, p[1].chunk_id))
        return Nearest(hits=tuple(found[:depth]), without=left_out)

    def report(
        self,
        query: SearchAllQuery,
        mode: RetrievalMode,
        answered: RetrievalMode,
        reason: FallbackReason | None,
    ) -> RetrievalOut:
        """Say how the search ran: the mode, who chose it and the embedding model, if it ran.

        Args:
            query: The search as asked.
            mode: The mode it set out to run.
            answered: The mode that answered.
            reason: Why BM25 answered instead, if it did.

        Returns:
            The result's ``retrieval``.
        """
        embedding = {ModelRole.EMBEDDING}  # the one model a search across libraries can use
        choice = ModeChoice(
            mode=mode,
            rerank=False,
            # Without a mode in the call, only the account's own makes it anything but BM25.
            source=ModeSource.CALL
            if query.mode
            else ModeSource.DEFAULT
            if mode is RetrievalMode.BM25
            else ModeSource.ACCOUNT,
            models={} if self.modes is None else self.modes.model_names(embedding, LibraryAi()),
        )
        return RetrievalOut.of(choice, answered, reason=reason)
