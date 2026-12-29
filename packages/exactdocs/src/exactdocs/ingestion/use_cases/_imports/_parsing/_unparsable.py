"""Why one file could not be parsed or chunked."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Unparsable:
    """Why one file could not be parsed or chunked."""

    reason: str
    """The job problem's reason: the error's type or the time limit, never the file's text."""
