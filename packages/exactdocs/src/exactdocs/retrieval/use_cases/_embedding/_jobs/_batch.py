"""Embed the next batch of a manifest's chunks and record what it spent."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.dtos import EmbedBatchCommand, EmbeddedBatchOut
from exactdocs.retrieval.errors import RetiredEmbeddingSpaceError
from exactdocs.retrieval.models import ManifestPaths
from exactdocs.retrieval.use_cases._embedding._input import embedding_text
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns
from exactdocs.retrieval.use_cases._spending import embedding_spend


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbedBatchUseCase:
    """Implements ``ports.driving.EmbedBatch``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""

    async def __call__(self, command: EmbedBatchCommand) -> EmbeddedBatchOut:
        """Embed the next chunks of the manifest without a vector, and record the usage.

        Args:
            command: The plan's version, manifest and space.

        Returns:
            What was stored; ``finished`` when nothing is left, or nothing may be sent any more.
        """
        runs = self.runs
        configured = await runs.configured()
        if configured is None or runs.vectors is None:
            return self._done()
        if not (await runs.providers.library_modes.ai_of(command.library)).enabled:
            return self._done()  # switched off meanwhile: nothing more of it is sent
        space = await runs.space(configured.target)
        if space is None or space.id != command.space_id:
            return self._done()  # the model changed: its own jobs embed the version
        local = configured.target.profile_kind in FREE_PROFILE_KINDS
        if runs.spend is not None and not local:  # before the batch: a used-up budget stops it
            await runs.spend.embedding_batch(command.library)  # a local model costs nothing (#284)
        vectors = runs.store()
        keys = await vectors.missing(space.id, command.manifest_id, runs.batch_size)
        sources = await runs.chunks.embedding_sources(command.manifest_id, keys)
        if not sources:  # nothing left, or found embedded by a job sharing chunks with this one
            return self._done(await vectors.count_missing(space.id, command.manifest_id))
        ordered = sorted(sources)
        titles: Mapping[str, str] = {}
        if runs.titles is not None:  # the plan's manifest: the job's library runs one job at a time
            paths = tuple(sorted({sources[k].article_path for k in ordered}))
            titles = await runs.titles.titles(
                ManifestPaths(manifest_id=command.manifest_id, paths=paths)
            )
        texts = [
            embedding_text(titles.get(sources[k].article_path, ""), sources[k]) for k in ordered
        ]
        embedded = await (await runs.model(configured)).embed_documents(texts)
        if runs.spend is not None:
            await runs.spend.ledger.add(
                embedding_spend(
                    runs.clock.now(),
                    input_tokens=embedded.input_tokens,
                    requests=embedded.requests,
                    library=command.library,
                    usd_per_million=runs.price(configured),
                    local=local,
                )
            )
        try:
            stored = await vectors.upsert(
                space.id, dict(zip(ordered, embedded.vectors, strict=True))
            )
            # Counted again rather than worked out: other jobs embed chunks shared with this one.
            left = await vectors.count_missing(space.id, command.manifest_id)
        except RetiredEmbeddingSpaceError:
            return self._done()
        return EmbeddedBatchOut(
            embedded=stored,
            input_tokens=embedded.input_tokens,
            left=left,
            finished=len(keys) < runs.batch_size or stored == 0,
        )

    @staticmethod
    def _done(left: int | None = None) -> EmbeddedBatchOut:
        """Say a batch embedded nothing and the job is done.

        Args:
            left: The chunks still without a vector; ``None`` when the job stops without counting.

        Returns:
            The batch.
        """
        return EmbeddedBatchOut(embedded=0, input_tokens=0, left=left, finished=True)
