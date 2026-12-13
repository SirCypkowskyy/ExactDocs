"""Ingestion plans and runs a version's embedding, through retrieval."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.errors import EmbeddingUnavailableError
from exactdocs.ingestion.models import EmbeddedBatch, EmbedPlan, VersionToEmbed
from exactdocs.retrieval.dtos import (
    EmbedBatchCommand,
    EmbedVersionCommand,
    FinishEmbeddingCommand,
    UnembeddedVersionsQuery,
)
from exactdocs.retrieval.errors import EmbeddingFailedError
from exactdocs.retrieval.ports.driving import (
    EmbedBatch,
    FinishEmbedding,
    ListUnembeddedVersions,
    PlanEmbedding,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalVersionEmbedder:
    """Implements ``ingestion.ports.driven.VersionEmbedder`` using retrieval."""

    plan_embedding: PlanEmbedding
    """Retrieval's plan of a version's embedding."""
    embed_batch_of: EmbedBatch
    """Retrieval's batch of a version's embedding."""
    finish_embedding: FinishEmbedding
    """Retrieval's switch of spaces."""
    list_unembedded_versions: ListUnembeddedVersions
    """Retrieval's list of versions not fully embedded."""

    async def plan(self, library: str, ref: str) -> EmbedPlan:
        """Pick the version's space and count what is missing.

        Args:
            library: The library ID.
            ref: The version.

        Returns:
            The plan.
        """
        plan = await self.plan_embedding(EmbedVersionCommand(library=library, ref=ref))
        return EmbedPlan(
            space_id=plan.space_id,
            manifest_id=plan.manifest_id,
            missing=plan.missing,
            created=plan.created,
            skipped=None if plan.skipped is None else plan.skipped.value,
        )

    async def embed_batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        """Embed the next batch of the plan's manifest.

        Args:
            library: The library ID.
            ref: The version.
            plan: The job's plan.

        Returns:
            What the batch embedded.

        Raises:
            EmbeddingUnavailableError: The provider failed for now; the job retries after a wait.
            EmbeddingFailedError: The embedding failed for good.
        """
        if plan.space_id is None or plan.manifest_id is None:
            return EmbeddedBatch(embedded=0, finished=True)
        command = EmbedBatchCommand(
            library=library, ref=ref, manifest_id=plan.manifest_id, space_id=plan.space_id
        )
        try:
            batch = await self.embed_batch_of(command)
        except EmbeddingFailedError as error:
            if error.transient:  # the job tries the batch again, after a wait
                raise EmbeddingUnavailableError(str(error)) from error
            raise
        return EmbeddedBatch(embedded=batch.embedded, finished=batch.finished, left=batch.left)

    async def finish(self, plan: EmbedPlan) -> None:
        """Switch to the plan's space once it covers every version.

        Args:
            plan: The job's plan.
        """
        if plan.space_id is not None:
            await self.finish_embedding(FinishEmbeddingCommand(space_id=plan.space_id))

    async def unembedded(self, library: str | None) -> Sequence[VersionToEmbed]:
        """Name the versions not fully embedded.

        Args:
            library: Only this library's; every library's when ``None``.

        Returns:
            The versions.
        """
        found = await self.list_unembedded_versions(UnembeddedVersionsQuery(library=library))
        return [VersionToEmbed(library=v.library, ref=v.ref) for v in found.versions]
