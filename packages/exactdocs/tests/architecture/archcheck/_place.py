"""The record the docstring comparison pairs between two revisions."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Place:
    """One spot in a source that can carry a docstring."""

    path: str
    """File the finding is reported in."""
    name: str
    """Qualified name, empty for the module itself."""
    text: str | None
    """Cleaned docstring, or None when there is none or it has no word."""
    line: int
    """1-based line of the definition."""
    shape: str
    """Signature and body without docstrings, or the whole statement of an assignment."""
    assigned: bool = False
    """Whether the place is an assignment, which is never followed under a new name."""
