"""Docstrings that do not describe a returned value."""

from collections.abc import Iterator


def total(values: list[int]) -> int:
    """Add values up.

    Args:
        values: The numbers.
    """
    return sum(values)


async def fetch() -> str:
    """Fetch it."""
    return "it"


def unannotated():
    """Return something without saying so."""
    return 1


def numbers() -> Iterator[int]:
    """Count up; a generator documents `Yields:`.

    Returns:
        Not the right section for a generator.
    """
    yield 1


def quoted() -> "int":
    """A string annotation that names a value."""
    return 1
