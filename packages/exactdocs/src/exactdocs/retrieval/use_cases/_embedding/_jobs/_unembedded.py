"""The versions the configured model's space does not cover."""

from dataclasses import dataclass

from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.dtos import UnembeddedVersionsOut, UnembeddedVersionsQuery, VersionRefOut
from exactdocs.retrieval.models import AiCaller
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns


@dataclass(frozen=True, slots=True, kw_only=True)
class ListUnembeddedVersionsUseCase:
    """Implements ``ports.driving.ListUnembeddedVersions``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""

    async def __call__(self, query: UnembeddedVersionsQuery) -> UnembeddedVersionsOut:
        """List the versions the configured model's space does not cover (all without a space).

        Args:
            query: Every library, or one.

        Returns:
            The versions; none when no embedding model or no vector store is configured, and
            none of a library while a budget its embedding counts to is used up, unless the
            model is a ``local`` one, which no budget stops (#284).
        """
        configured = await self.runs.configured()
        if configured is None or self.runs.vectors is None:
            return UnembeddedVersionsOut(versions=[])
        space = await self.runs.space(configured.target)
        local = configured.target.profile_kind in FREE_PROFILE_KINDS
        spent: dict[str, bool] = {}
        versions: list[VersionRefOut] = []
        for v in await self.runs.active_versions(query.library):
            if space is not None and await self.runs.covers(space, v.manifest_id):
                continue
            if v.library not in spent:
                spent[v.library] = not local and await self._spent(v.library)
            if not spent[v.library]:
                versions.append(VersionRefOut(library=v.library, ref=v.ref))
        return UnembeddedVersionsOut(versions=versions)

    async def _spent(self, library: str) -> bool:
        """Say whether a budget keeps the library from being embedded now.

        Its versions are queued again when the window resets, not now: a job would only stop
        before its first batch.

        Args:
            library: The library.

        Returns:
            True when a budget its embedding counts to is used up.
        """
        if self.runs.spend is None:
            return False
        scopes = AiCaller(library=library).embedding_scopes()
        return await self.runs.spend.reached(scopes) is not None
