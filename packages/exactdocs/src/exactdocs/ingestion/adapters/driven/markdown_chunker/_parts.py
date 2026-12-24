"""Split a section that is too long at its top-level blocks."""

from dataclasses import replace

from exactdocs.ingestion.adapters.driven.markdown_chunker._piece import Piece
from exactdocs.ingestion.adapters.driven.markdown_chunker._section import Section


def bound(*limits: int | None) -> int | None:
    """Return the smallest of the given size bounds.

    Args:
        *limits: Bounds in characters; ``None`` is no bound.

    Returns:
        The smallest bound, or ``None`` when none is set.
    """
    return min((limit for limit in limits if limit is not None), default=None)


def split_section(section: Section, ceiling: int, offsets: list[int]) -> list[Piece]:
    """Split a section at its top-level blocks into the fewest parts within ``ceiling``, in order.

    Each part takes the blocks that follow while they fit; a block longer than ``ceiling`` is a
    part of its own. The blank lines after a block stay with it, and the lines before the first
    block (blank) with the first part, so every part starts with a block. A heading is never
    left alone: the first part holds it and the block after it, however long that block is.

    Args:
        section: A section longer than ``ceiling``.
        ceiling: The most characters a part may hold.
        offsets: Characters before each line of the body, and the body's length last.

    Returns:
        One piece per part, numbered from 0 (``Section.part``).
    """
    inside = [line for line in section.blocks if section.start <= line < section.end]
    # Never before the first block (that part would be blank), nor right after the heading.
    cuts = [*inside[2 if section.level else 1 :], section.end]
    parts: list[Piece] = []
    start = end = section.start
    for cut in cuts:
        if end > start and offsets[cut] - offsets[start] > ceiling:
            parts.append(_part(section, start, end, offsets, part=len(parts)))
            start = end
        end = cut
    parts.append(_part(section, start, end, offsets, part=len(parts)))
    return parts


def _part(section: Section, start: int, end: int, offsets: list[int], *, part: int) -> Piece:
    """Make the piece of one part of a split section.

    Args:
        section: The section split.
        start: The part's first line.
        end: One past its last line.
        offsets: Characters before each line of the body, and the body's length last.
        part: Its index among the section's parts (after the first, it has no heading line).

    Returns:
        The piece, named after the section.
    """
    size = offsets[end] - offsets[start]
    return Piece(
        sections=[replace(section, start=start, end=end, size=size, part=part, split=True)],
        size=size,
    )
