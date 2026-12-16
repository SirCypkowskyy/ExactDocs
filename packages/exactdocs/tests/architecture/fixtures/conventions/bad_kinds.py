"""What a kinds module may not hold, checked as `pkg/kinds.py`."""

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final


class Size(StrEnum):
    """How big a thing is."""

    SMALL = "small"


class Shape(StrEnum):
    """A closed set with behaviour: it belongs in ``models``."""

    ROUND = "round"

    def corners(self) -> int:
        """Not a member.

        Returns:
            How many corners it has.
        """
        return 0


class Level(IntEnum):
    """Not text: a closed set of text values only."""

    LOW = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Box:
    """Not a closed set."""

    size: Size
    """Its size."""


def smallest() -> Size:
    """Not a declaration.

    Returns:
        The smallest size.
    """
    return Size.SMALL


SMALL_SIZES = frozenset({Size.SMALL})
"""Not `Final`."""
LIMIT: Final[int] = 3
"""`Final`, but not a set of this module's enums: it belongs in ``constants``."""
