"""Errors about a library's settings: chunking, paths, schedule, context7.json, sources files."""

from enum import StrEnum

from exactdocs_kernel import ValidationError


class InvalidChunkingConfigError(ValidationError):
    """The chunking settings are out of range, or name a chunker that is not supported."""

    code = "invalid_chunking_config"

    def __init__(self, reason: str = "split_depth must be between 1 and 6") -> None:
        """Say which chunking setting is wrong.

        Args:
            reason: What is out of range or not supported.
        """
        super().__init__(f"invalid chunking settings: {reason}")


class PatternProblem(StrEnum):
    """Why a path pattern is refused."""

    EMPTY = "a pattern is empty, too long or has control characters"
    PATH = "a pattern must use '/' and no '..' parts"
    BRACE = "a pattern has a '{' without its '}'"
    TOO_MANY = "too many patterns"


class InvalidPathPatternError(ValidationError):
    """A path pattern of the doc selection cannot be used."""

    code = "invalid_path_pattern"

    def __init__(self, problem: PatternProblem) -> None:
        """Say why the pattern is refused.

        Args:
            problem: What is wrong with the pattern.
        """
        super().__init__(f"invalid path pattern: {problem.value}")


class InvalidContext7Error(ValidationError):
    """A repository's ``context7.json`` cannot be used; it is reported as a warning and ignored."""

    code = "invalid_context7"

    def __init__(self, reason: str) -> None:
        """Say why the file is ignored.

        Args:
            reason: What is wrong with ``context7.json``.
        """
        super().__init__(f"context7.json is ignored: {reason}")


class InvalidAutoSyncError(ValidationError):
    """A library's schedule (tag pattern, retention or interval) cannot be used."""

    code = "invalid_auto_sync"

    def __init__(self, problem: str) -> None:
        """Say what is wrong with the schedule.

        Args:
            problem: Which setting is out of range or malformed.
        """
        super().__init__(f"invalid schedule: {problem}")


class InvalidSourcesError(ValidationError):
    """A library of a sources file declares a setting the server cannot store."""

    code = "invalid_sources"

    def __init__(self, index: int, library_id: str, reason: str) -> None:
        """Name the entry and say what is wrong with it.

        Args:
            index: The entry's position in ``libraries``, from 0.
            library_id: The entry's library ID, or its URL's position when it has none.
            reason: The underlying error's message (it never repeats a URL).
        """
        super().__init__(f"libraries[{index}] ({library_id}): {reason}")
