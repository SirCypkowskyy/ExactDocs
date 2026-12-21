"""How a job's list of skipped files is capped: one last entry counts the files past the cap.

Skipped files a job lists; the rest are only counted in a last entry.
"""

from exactdocs.ingestion.constants import MAX_JOB_PROBLEMS
from exactdocs.ingestion.models._jobs._problems import FileProblem, ProblemCode


def _dropped_reason(count: int) -> str:
    """Say how many skipped files are not listed.

    Args:
        count: How many.

    Returns:
        The ``truncated`` marker's reason.
    """
    return f"{count} more skipped files are not listed"


def _dropped(marker: FileProblem) -> int:
    """Read how many skipped files a ``truncated`` marker counts.

    Args:
        marker: The marker.

    Returns:
        The count its reason starts with.
    """
    return int(marker.reason.split()[0])


def capped(
    problems: tuple[FileProblem, ...], skip: FileProblem, *, notes: int
) -> tuple[FileProblem, ...]:
    """Add a skipped file to a job's problems, or count it once ``MAX_JOB_PROBLEMS`` are listed.

    Past the cap, one ``truncated`` marker counts the skipped files that are not listed.

    Args:
        problems: The job's problems so far.
        skip: The skipped file.
        notes: How many of ``problems`` are notes on imported files, which do not count.

    Returns:
        The problems with the file listed or counted.
    """
    if len(problems) - notes < MAX_JOB_PROBLEMS:
        return (*problems, skip)
    # The marker is the last skip-sized entry; notes may have been appended after it.
    marker = next((i for i, p in enumerate(problems) if p.code is ProblemCode.TRUNCATED), None)
    if marker is None:
        problem = FileProblem(path="", code=ProblemCode.TRUNCATED, reason=_dropped_reason(1))
        return (*problems, problem)
    dropped = _dropped(problems[marker]) + 1
    listed = list(problems)
    listed[marker] = FileProblem(
        path="", code=ProblemCode.TRUNCATED, reason=_dropped_reason(dropped)
    )
    return tuple(listed)


def skipped(problems: tuple[FileProblem, ...]) -> int:
    """Count the files a job left out of the version, including the ones past the cap.

    Args:
        problems: The job's problems.

    Returns:
        How many files were skipped.
    """
    return sum(_dropped(p) if p.code is ProblemCode.TRUNCATED else p.code.is_skip for p in problems)
