"""Which manifests may go, and removing their chunks and cached answers."""

from collections.abc import Sequence
from datetime import datetime

from exactdocs.retrieval.constants._queries import UNKNOWN_MANIFEST_GRACE
from exactdocs.retrieval.dtos import RemovedChunks
from exactdocs.retrieval.models import IndexedManifest, ManifestStatus
from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    AgentAnswerCache,
    ChunkRepository,
    HypotheticalAnswerCache,
)
from exactdocs.retrieval.use_cases._external import ExternalIndexes


async def confirmed_removals(
    manifests: ActiveManifests,
    candidates: Sequence[IndexedManifest],
    *,
    now: datetime,
    pending_too: bool,
) -> list[str]:
    """Pick the manifests safe to remove, asking the catalog twice.

    Removable: pending in the catalog (when ``pending_too``), or unknown to it and older than
    the grace period. Everything else stays, including a status we cannot name. The second
    question comes right before the delete and narrows the window in which a manifest could
    be activated; it cannot close it, as that would take a transaction across both domains.

    Args:
        manifests: What the catalog says about manifests.
        candidates: The indexed manifests that matched the caller's filters.
        now: The current time, for the grace period.
        pending_too: Whether manifests the catalog holds as pending may go too.

    Returns:
        The IDs of the manifests to remove.
    """
    unknown_before = now - UNKNOWN_MANIFEST_GRACE
    survivors = list(candidates)
    for _ in range(2):
        statuses = await manifests.statuses([m.manifest_id for m in survivors])
        survivors = [
            m
            for m in survivors
            if ((status := statuses.get(m.manifest_id)) is None and m.indexed_at < unknown_before)
            or (pending_too and status is ManifestStatus.PENDING)
        ]
        if not survivors:
            break
    return [m.manifest_id for m in survivors]


async def remove_manifests(
    chunks: ChunkRepository,
    hypotheses: HypotheticalAnswerCache,
    doomed: Sequence[str],
    answers: AgentAnswerCache | None = None,
    external: ExternalIndexes | None = None,
) -> RemovedChunks:
    """Remove manifests' chunks, then the cached answers for them (a changed version invalidates).

    The external backends go first: if one does not answer, nothing is deleted and the job
    fails, so the next collection finds the manifests again and retries.

    Args:
        chunks: The chunk store.
        hypotheses: HyDE's cached answers.
        doomed: The manifests to remove.
        answers: The agentic answer cache, if any.
        external: The external backends, if any.

    Returns:
        What was removed.
    """
    if external is not None:
        await external.forget(doomed)
    removed = await chunks.remove(doomed)
    if doomed:
        await hypotheses.forget(doomed)
        if answers is not None:
            await answers.forget(doomed)
    return RemovedChunks.from_model(removed)
