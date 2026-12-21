"""The instruction files an import keeps with its version (RET-08)."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.constants import INSTRUCTIONS_NOT_READ, MAX_INSTRUCTION_FILE_BYTES
from exactdocs.ingestion.models import (
    Credential,
    ImportedInstruction,
    ImportSource,
    InstructionPolicy,
    Job,
    ProblemCode,
    RefKind,
    instruction_candidates,
)
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    GuidancePolicy,
    JobProgress,
    RepositoryFiles,
)
from exactdocs.ingestion.use_cases._imports._instructions import Instructions
from exactdocs.ingestion.use_cases._imports._reading._files import instructions_of
from exactdocs.ingestion.use_cases._repositories._refs import full_refs
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class InstructionFiles:
    """Keeps a commit's ``AGENTS.md`` and ``CLAUDE.md`` files if the library keeps them (RET-08)."""

    guidance: GuidancePolicy | None
    """Says whether the library keeps its instruction files; without it none are kept."""
    files: RepositoryFiles | None
    """Reads the instruction files; without it none are kept."""
    checkpoints: Checkpoints
    """Makes the fetch a durable step."""

    async def keep(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        paths: Sequence[str],
        progress: JobProgress,
    ) -> tuple[ImportedInstruction, ...]:
        """Keep the commit's instruction files when the library's repo guidance is on (a step).

        The root's and every selected file's folder's ``AGENTS.md`` / ``CLAUDE.md``, also
        outside the selected paths, each read on its own (``RepositoryFiles``): one too big, not
        text or not a regular file is listed as a problem and the others are kept, and a read
        that fails altogether is listed too (``instruction_files``). Reading the setting is part
        of the step, so a resumed import keeps what its first run decided.

        Args:
            job: The import.
            source: The library's repository and selection.
            credential: Its credential, if any.
            paths: The selected files.
            progress: Where problems are listed.

        Returns:
            The files kept; none with repo guidance off.
        """
        found = await self.checkpoints.step(
            "fetch the instruction files",
            lambda: self._fetch_instructions(job, source, credential, paths),
        )
        for skip in found.skipped:
            await progress.problem(skip.path, skip.code, skip.reason)
        if found.failure is not None:
            await progress.problem("", ProblemCode.INSTRUCTION_FILES, found.failure)
        return found.files

    async def _fetch_instructions(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        paths: Sequence[str],
    ) -> Instructions:
        """Fetch and read the instruction files, if the library keeps them; never raises.

        They are a nicety for agentic retrieval: a fetch that fails is logged (by class) and
        the version is imported without them, never failed.

        Args:
            job: The import.
            source: The library's repository and selection.
            credential: Its credential, if any.
            paths: The selected files.

        Returns:
            The files read and the ones turned away.
        """
        if (
            self.guidance is None
            or self.files is None
            or job.commit_sha is None
            or job.version is None
        ):
            return Instructions()
        if await self.guidance.instruction_policy(job.library) is not InstructionPolicy.KEEP:
            return Instructions()
        wanted = instruction_candidates(paths)
        try:
            found = await self.files.read_files(
                source.url,
                job.commit_sha,
                wanted,
                max_bytes=MAX_INSTRUCTION_FILE_BYTES,
                refs=full_refs(job.ref_kind or RefKind.COMMIT, job.version),
                credential=credential,
            )
        except DomainError as error:  # expected: unreachable, auth, ...
            log.warning("no instruction files for %s: %s", job.library, type(error).__name__)
            return Instructions(failure=f"{INSTRUCTIONS_NOT_READ} ({type(error).__name__})")
        except Exception:  # never a reason to fail an import
            log.exception("no instruction files for %s", job.library)
            return Instructions(failure=INSTRUCTIONS_NOT_READ)
        return instructions_of(wanted, found)
