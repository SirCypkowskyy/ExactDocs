"""What a report breaks counts down by, and whom a leaderboard ranks."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class Subject(StrEnum):
    """Who or what a leaderboard ranks."""

    LIBRARIES = "libraries"
    """Libraries, by how much they were used: always available."""
    PEOPLE = "people"
    """People: only while the operator has it on, and only those who opted in."""


class Grouping(StrEnum):
    """What a usage report breaks its counts down by."""

    NONE = "none"
    """No breakdown: the totals per period only."""
    LIBRARY = "library"
    """Per library."""
    ACCOUNT = "account"
    """Per person (only those shown by name; the rest summed into one group)."""
    CREDENTIAL = "token"
    """Per person and API token (the same rule as per person)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Person:
    """Someone who may be shown by name: they opted in, and the account is enabled."""

    id: str
    """The account ID."""
    username: str
    """The username."""


def ranks(values: Mapping[str, int]) -> dict[str, int]:
    """Rank subjects by value, highest first; equal values share a rank (1, 2, 2, 4).

    A subject with nothing counted (0 or less) has no rank.

    Args:
        values: Each subject's value.

    Returns:
        Each ranked subject's rank.
    """
    ordered = sorted((v, k) for k, v in values.items() if v > 0)
    ordered.reverse()
    ranked: dict[str, int] = {}
    previous: int | None = None
    rank = 0
    for position, (value, subject) in enumerate(ordered, start=1):
        if value != previous:
            rank, previous = position, value
        ranked[subject] = rank
    return ranked
