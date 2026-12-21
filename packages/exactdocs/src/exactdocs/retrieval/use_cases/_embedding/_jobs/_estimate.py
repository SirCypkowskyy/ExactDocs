"""What the configured model has left to embed, and its price."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import EmbeddingEstimateOut
from exactdocs.retrieval.models import ManifestPaths, PendingChunks
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns
from exactdocs.retrieval.use_cases._spending import estimated_usd


@dataclass(frozen=True, slots=True, kw_only=True)
class EstimateEmbeddingUseCase:
    """Implements ``ports.driving.EstimateEmbedding``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""

    async def __call__(self) -> EmbeddingEstimateOut:
        """Count what the configured model has not embedded, and price it.

        Returns:
            The estimate; zeros and no model when no embedding model is configured. Fails with
            ``VectorStoreUnavailableError`` when the instance has no vector store.
        """
        configured = await self.runs.configured()
        if configured is None:
            return EmbeddingEstimateOut(
                model=None,
                space_id=None,
                versions=0,
                chunks=0,
                characters=0,
                estimated_tokens=0,
                usd_per_million_tokens=None,
                estimated_usd=None,
            )
        space = await self.runs.space(configured.target)
        versions = await self.runs.active_versions()
        pending = await self.runs.store().pending(
            None if space is None else space.id, [v.manifest_id for v in versions]
        )
        pending = pending.with_titles(await self._titles(pending))
        price = self.runs.price(configured)
        return EmbeddingEstimateOut(
            model=str(configured.ref),
            space_id=None if space is None else space.id,
            versions=len(versions),
            chunks=pending.chunks,
            characters=pending.characters,
            estimated_tokens=pending.estimated_tokens,
            usd_per_million_tokens=price,
            estimated_usd=estimated_usd(pending.estimated_tokens, price),
        )

    async def _titles(self, pending: PendingChunks) -> dict[tuple[str, str], str]:
        """Read the titles the pending chunks are embedded with: one lookup per manifest.

        Args:
            pending: The chunks, per article.

        Returns:
            The title of each (manifest ID, article path).
        """
        if self.runs.titles is None:
            return {}
        by_manifest: dict[str, set[str]] = {}
        for article in pending.articles:
            by_manifest.setdefault(article.manifest_id, set()).add(article.article_path)
        found: dict[tuple[str, str], str] = {}
        for manifest_id, paths in sorted(by_manifest.items()):
            titles = await self.runs.titles.titles(
                ManifestPaths(manifest_id=manifest_id, paths=tuple(sorted(paths)))
            )
            found |= {(manifest_id, path): title for path, title in titles.items()}
        return found
