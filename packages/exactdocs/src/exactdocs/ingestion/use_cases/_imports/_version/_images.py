"""The images an import fetches outside its selection, and the ones it leaves out."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.constants import MAX_IMAGES, OUTSIDE_IMAGES_BATCH
from exactdocs.ingestion.errors import FilesOverBudgetError, RepositoryTooLargeError
from exactdocs.ingestion.models import (
    Credential,
    ImportedImage,
    ImportSource,
    Job,
    ProblemCode,
    RefKind,
)
from exactdocs.ingestion.ports.driven import Checkpoints, GitGateway, JobProgress
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._missing import MissingImage
from exactdocs.ingestion.use_cases._imports._reading._images import read_images
from exactdocs.ingestion.use_cases._imports._skips import Skip
from exactdocs.ingestion.use_cases._imports._version._reasons import too_large
from exactdocs.ingestion.use_cases._repositories._refs import full_refs


@dataclass(frozen=True, slots=True, kw_only=True)
class OutsideImages:
    """Fetches the referenced images the first checkout lacked, in a durable step of their own."""

    gateway: GitGateway
    """Fetches the images by their literal paths."""
    checkpoints: Checkpoints
    """Makes the fetch a durable step."""

    async def add(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        taken: ImageBudget,
        progress: JobProgress,
    ) -> tuple[ImportedImage, ...]:
        """Add the images outside the selection (a step) to ``taken``'s; list the ones left out.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            taken: The images the checkout held, with their budget.
            progress: Where the images left out are listed.

        Returns:
            Every image the version keeps.
        """
        outside = await self.checkpoints.step(
            "fetch the images outside the selection",
            lambda: self._outside_images(job, source, credential, taken),
        )
        for skip in (
            *taken.skipped,
            *outside.skipped,
            *(MissingImage(path=p) for p in outside.absent),
        ):
            await progress.problem(
                skip.path.encode(errors="replace").decode(), skip.code, skip.reason
            )
        return (*taken.images, *outside.images)

    async def _outside_images(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        taken: ImageBudget,
    ) -> ImageBudget:
        """Fetch the images the first checkout lacked (outside the selection).

        Returns only what this step adds (its images, skips and the paths the commit lacks), on
        what is left of ``taken``'s budget: the images of the checkout are stored once, by the
        step that read them.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            taken: The images the checkout held, with their budget.

        Returns:
            What this step adds, on what is left of ``taken``'s budget.
        """
        outside = ImageBudget(
            per_image=taken.per_image, total=taken.total, count=taken.count, used=taken.used
        )
        if not (taken.absent and job.commit_sha and job.version):
            outside.absent = list(taken.absent)
            return outside
        refs = full_refs(job.ref_kind or RefKind.COMMIT, job.version)
        size = OUTSIDE_IMAGES_BATCH
        pending = [taken.absent[i : i + size] for i in range(0, len(taken.absent), size)]
        fits = False  # a fetch of no file passed the fetch limits
        while pending:
            batch = pending.pop(0)
            left = outside.total - outside.used
            if outside.count >= MAX_IMAGES or left <= 0:
                reason = "the version's image budget is used up"
                outside.skipped.extend(
                    Skip(code=ProblemCode.IMAGE_BUDGET, reason=reason, path=p) for p in batch
                )
                continue
            try:
                async with self.gateway.fetch_files(
                    source.url,
                    job.commit_sha,
                    batch,
                    max_bytes=left + outside.per_image,
                    refs=refs,
                    credential=credential,
                ) as folder:
                    outside.absent += await asyncio.to_thread(read_images, folder, batch, outside)
            except (FilesOverBudgetError, RepositoryTooLargeError) as error:
                if isinstance(error, RepositoryTooLargeError) and not fits:
                    # A setting may trip before any file (the trees and index alone): then
                    # every half would too, so skip them all instead (#717).
                    tripped = await self._fetch_limit_tripped(
                        source, job.commit_sha, refs, credential
                    )
                    fits = tripped is None
                    if tripped is not None:
                        reason = too_large(tripped)
                        outside.skipped.extend(
                            Skip(code=ProblemCode.TOO_LARGE, reason=reason, path=p)
                            for part in (batch, *pending)
                            for p in part
                        )
                        break
                # Referenced files are not all images: halve the batch to find the big ones.
                if len(batch) > 1:
                    half = len(batch) // 2
                    pending[:0] = [batch[:half], batch[half:]]
                else:
                    outside.skipped.append(
                        Skip(code=ProblemCode.TOO_LARGE, reason=too_large(error), path=batch[0])
                    )
        return outside

    async def _fetch_limit_tripped(
        self,
        source: ImportSource,
        commit_sha: str,
        refs: Sequence[str],
        credential: Credential | None,
    ) -> RepositoryTooLargeError | None:
        """Fetch none of the commit's files; return the fetch limit that trips anyway, if one does.

        Args:
            source: The library's settings.
            commit_sha: The commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The error of the setting that trips without a file, or ``None`` when none does (a
            ``FilesOverBudgetError`` too: no file has no budget to go over, so none tripped).
        """
        try:
            async with self.gateway.fetch_files(
                source.url, commit_sha, (), max_bytes=0, refs=refs, credential=credential
            ):
                return None
        except RepositoryTooLargeError as error:
            return error
        except FilesOverBudgetError:
            return None
