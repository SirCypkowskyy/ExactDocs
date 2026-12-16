"""A kinds module done right, checked as `pkg/kinds.py`: closed sets and `Final` sets of them."""

from enum import StrEnum
from typing import Final


class Size(StrEnum):
    """How big a thing is."""

    SMALL = "small"
    LARGE = "large"


class Unit(StrEnum):
    """A unit of measure; each kind of unit lists its own."""


class Length(Unit):
    """A unit of length."""

    METRE = "m"
    """One metre."""


SMALL_SIZES: Final[frozenset[Size]] = frozenset({Size.SMALL})
"""Sizes that fit in a pocket."""
BY_NAME: Final[dict[str, Size]] = {"s": Size.SMALL, "l": Size.LARGE}
"""Each size by its short name."""
