"""The instance's embedding model, its spaces and which versions they cover."""

import asyncio
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._spending import DEFAULT_EMBEDDING_BATCH, NO_VECTOR_STORE
from exactdocs.retrieval.errors import ProviderUnsupportedError, VectorStoreUnavailableError
from exactdocs.retrieval.models import EmbeddingSpace, ManifestStatus
from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    ArticleTitles,
    ChunkRepository,
    EmbeddingModels,
    Embeddings,
    VectorIndex,
)
from exactdocs.retrieval.use_cases._embedding._active_version import ActiveVersion
from exactdocs.retrieval.use_cases._embedding._configured import ConfiguredEmbedding
from exactdocs.retrieval.use_cases._embedding._search_space import SearchSpace
from exactdocs.retrieval.use_cases._embedding._spaces import current_space
from exactdocs.retrieval.use_cases._embedding._target import EmbeddingTarget
from exactdocs.retrieval.use_cases._providers import AiProviders
from exactdocs.retrieval.use_cases._spending import AiSpend, PriceBook
from exactdocs_kernel import Clock, SystemClock


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingRuns:
    """The instance's embedding model, its spaces and which versions they cover (RET-01).

    The embedding role is instance-wide: a library can only opt out (AI off), and then nothing
    of it is ever sent. Everything is read at each call, so a changed role or profile counts at
    once: the space of the configured model is the newest one it made that is not retired.
    """

    providers: AiProviders
    """The profiles, the roles and each library's overrides."""
    vectors: VectorIndex | None
    """The vector store; without one nothing is embedded."""
    chunks: ChunkRepository
    """The indexed manifests and their chunks."""
    manifests: ActiveManifests
    """Which manifests are active (the catalog answers)."""
    models: EmbeddingModels | None = None
    """Wraps the embedder the factory builds; without it nothing can be embedded."""
    titles: ArticleTitles | None = None
    """Article titles, part of what is embedded; without it they are left out."""
    spend: AiSpend | None = None
    """Where usage is recorded and the embedding budget checked; without it neither is."""
    prices: PriceBook = field(default_factory=PriceBook)
    """Prices the embedding model; without a list only overrides and free kinds are priced."""
    clock: Clock = field(default_factory=SystemClock)
    """Stamps spaces and usage."""
    dimensions: int | None = None
    """The configured dimensions of the embedding role, if any."""
    batch_size: int = DEFAULT_EMBEDDING_BATCH
    """Chunks per call and per batch of a job."""
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False, compare=False)
    """One plan or finish at a time: two jobs never create two spaces for one model."""

    async def configured(self) -> ConfiguredEmbedding | None:
        """Resolve the embedding role to its profile, as they are now.

        Returns:
            The role, or ``None`` when no model is configured or its profile is missing.
        """
        ref = self.providers.roles.embedding
        if ref is None:
            return None
        profile = await self.providers.profile(ref.profile)
        if profile is None:
            return None
        target = EmbeddingTarget(
            profile_kind=profile.kind.value, model=ref.model, dimensions=self.dimensions
        )
        return ConfiguredEmbedding(target=target, ref=ref, profile=profile)

    async def space(self, target: EmbeddingTarget) -> EmbeddingSpace | None:
        """Find the configured model's space.

        Args:
            target: The configured model.

        Returns:
            Its newest space that is not retired, or ``None``.
        """
        vectors = self.store()
        return current_space(target, await vectors.spaces())

    async def model(self, configured: ConfiguredEmbedding) -> Embeddings:
        """Build the configured model, from its profile as it is now.

        Args:
            configured: The role.

        Returns:
            The model, ready to call.

        Raises:
            ProviderUnsupportedError: This process cannot call it.
        """
        if self.models is None:
            raise ProviderUnsupportedError(configured.ref.profile, "this process embeds nothing")
        handle = await self.providers.factory.embedder(configured.profile, configured.ref.model)
        return self.models.bind(
            handle,
            name=str(configured.ref),
            dimensions=self.dimensions,
            batch_size=self.batch_size,
        )

    async def active_versions(self, library: str | None = None) -> list[ActiveVersion]:
        """List the versions with an active manifest, of libraries with AI on.

        Args:
            library: Only this library's (any letter case); every library's when ``None``.

        Returns:
            The versions, by library and version.
        """
        indexed = await self.chunks.find_manifests(
            manifest_id=None, library=None, indexed_before=None
        )
        if library is not None:
            indexed = [m for m in indexed if m.library.lower() == library.lower()]
        statuses = await self.manifests.statuses([m.manifest_id for m in indexed])
        enabled: dict[str, bool] = {}
        found: list[ActiveVersion] = []
        for manifest in indexed:
            if statuses.get(manifest.manifest_id) is not ManifestStatus.ACTIVE:
                continue
            if manifest.library not in enabled:
                ai = await self.providers.library_modes.ai_of(manifest.library)
                enabled[manifest.library] = ai.enabled
            if enabled[manifest.library]:
                found.append(
                    ActiveVersion(
                        library=manifest.library,
                        ref=manifest.version_id.removeprefix(f"{manifest.library}/"),
                        manifest_id=manifest.manifest_id,
                    )
                )
        return sorted(found, key=lambda v: (v.library, v.ref))

    async def covers(self, space: EmbeddingSpace, manifest_id: str) -> bool:
        """Say whether every chunk of a manifest has a vector in the space.

        Args:
            space: The space.
            manifest_id: The manifest.

        Returns:
            True when nothing of it is left to embed.
        """
        return (await self.store().coverage(space.id, manifest_id)).complete

    async def search_space(self, manifest_id: str) -> SearchSpace:
        """Find the space a version's vector search must use, if it covers the version.

        Args:
            manifest_id: The version's active manifest.

        Returns:
            Not searchable while the configured model's space does not cover the version yet
            (or does not exist); searchable in that space when it does; searchable with no
            space when no embedding model or no vector store is configured (the pipeline
            decides).
        """
        configured = await self.configured()
        if configured is None or self.vectors is None:
            return SearchSpace(searchable=True, space=None)
        space = await self.space(configured.target)
        if space is None or not await self.covers(space, manifest_id):
            return SearchSpace(searchable=False, space=None)
        return SearchSpace(searchable=True, space=space)

    def price(self, configured: ConfiguredEmbedding) -> float | None:
        """Look up the configured model's input price.

        Args:
            configured: The role.

        Returns:
            US dollars per million input tokens, or ``None`` when unknown.
        """
        price = self.prices.price(configured.ref, configured.target.profile_kind)
        return None if price is None else price.input_usd_per_million

    def store(self) -> VectorIndex:
        """Return the vector store.

        Returns:
            It.

        Raises:
            VectorStoreUnavailableError: The instance has none.
        """
        if self.vectors is None:
            raise VectorStoreUnavailableError(NO_VECTOR_STORE)
        return self.vectors
