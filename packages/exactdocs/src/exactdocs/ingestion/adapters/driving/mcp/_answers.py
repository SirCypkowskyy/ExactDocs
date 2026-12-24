"""The lines the tools answer with; ref names in them are untrusted."""

from collections.abc import Sequence

from fastmcp.tools import ToolResult
from mcp.types import TextContent

from exactdocs.ingestion.adapters.driving.mcp._known_library import KnownLibrary
from exactdocs.ingestion.constants._mcp import (
    MAX_ANSWER_ERROR,
    MAX_ANSWER_PATHS,
    MAX_ANSWER_REF,
    READ_SUFFIXES,
)
from exactdocs.ingestion.dtos import JobSummary, SyncedVersion
from exactdocs.ingestion.models import SyncStatus
from exactdocs_kernel import NOTICE


def cut_ref(ref: str) -> str:
    """Repeat an untrusted ref name on one line, at most ``MAX_ANSWER_REF`` characters.

    Args:
        ref: The ref.

    Returns:
        The ref, whitespace collapsed and cut.
    """
    return " ".join(ref.split())[:MAX_ANSWER_REF]


def queued_line(library: str, ref: str, commit_sha: str, job_id: str) -> str:
    """Say an import was queued.

    Args:
        library: The library ID.
        ref: The version.
        commit_sha: The commit it was pinned to.
        job_id: The import.

    Returns:
        The line.
    """
    return f"queued {library}@{cut_ref(ref)} ({commit_sha[:7]}), job {job_id}"


def indexed_line(known: KnownLibrary, ref: str) -> str:
    """Say a version is indexed already.

    Args:
        known: The library.
        ref: The version.

    Returns:
        The line.
    """
    sha = known.versions.get(ref, "")[:7]
    return f"already indexed: {known.id}@{cut_ref(ref)}" + (f" ({sha})" if sha else "")


def synced_line(version: SyncedVersion) -> str:
    """One line for a version a re-sync looked at: its status, its job, the error code.

    Args:
        version: What the re-sync did with it.

    Returns:
        The line.
    """
    parts = [f"{cut_ref(version.ref)}: {version.status}"]
    if version.job_id and version.status is not SyncStatus.UP_TO_DATE:
        parts.append(f"job {version.job_id}")
    if version.error_code:
        parts.append(version.error_code)
    return ", ".join(parts)


def _paths(paths: Sequence[str]) -> str:
    """Name a library's include paths on one line, at most ``MAX_ANSWER_PATHS`` characters.

    Args:
        paths: The paths.

    Returns:
        ``paths: ...``, or that none is set.
    """
    if not paths:
        return "paths: none set"
    return f"paths: {' '.join(', '.join(paths).split())}"[:MAX_ANSWER_PATHS]


def no_articles_line(line: str, known: KnownLibrary) -> str:
    """Add the library's paths and the types read to a ``no_articles`` line.

    ``add_docs`` is offered only while the library has no imported version: after that it
    refuses new paths.

    Args:
        line: The job's line.
        known: Its library.

    Returns:
        The line.
    """
    line = f"{line}; {_paths(known.include_paths)}; reads {READ_SUFFIXES}"
    if known.versions:
        return line
    return f"{line}; add_docs with this library and new paths replaces them"


def status_line(job: JobSummary, *, with_id: bool = False) -> str:
    """One line for a job: state, library and version, files done of total, the error.

    Args:
        job: The job.
        with_id: Name the job too (in a list).

    Returns:
        The line.
    """
    target = job.library + (f"@{cut_ref(job.version)}" if job.version else "")
    parts = [f"{job.state}: {target}", f"files {job.done}/{job.total}"]
    if job.error_code:
        message = " ".join((job.error or "").split())[:MAX_ANSWER_ERROR]
        parts.append(f"{job.error_code}: {message}" if message else job.error_code)
    if with_id:
        parts.append(f"job {job.id}")
    return ", ".join(parts)


def tool_answer(lines: Sequence[str]) -> ToolResult:
    """The notice, then the lines.

    Args:
        lines: The answer.

    Returns:
        The tool result.
    """
    return ToolResult(
        content=[
            TextContent(type="text", text=NOTICE),
            TextContent(type="text", text="\n".join(lines)),
        ]
    )
