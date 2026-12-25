"""``Section``: the lines from one heading to the next."""

from dataclasses import dataclass, field


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows as lines come
class Section:
    """The lines from one top-level heading to the next (``level`` 0: before the first)."""

    level: int
    """Heading level 1-6 (``#`` to ``######``); 0 for the text before the first heading."""
    path: tuple[str, ...]
    """Every heading above it, whatever the split level."""
    anchor: str
    """GitHub-style slug of the heading; empty before the first heading."""
    start: int
    """First line."""
    end: int
    """One past the last line."""
    fences: list[tuple[int, str]] = field(default_factory=list)
    """First line and language of each fenced code block that names one, in order."""
    blocks: list[int] = field(default_factory=list)
    """First line of each top-level block in it, in order (the heading first)."""
    size: int = 0
    """Characters."""
    part: int = 0
    """Index of the part among the parts of a section split at its blocks; 0 for the first (or a
    section not split). A part after the first has no heading line."""
    split: bool = False
    """Whether this is a part of a section split at its blocks (``part`` says which)."""

    @property
    def languages(self) -> list[str]:
        """Languages of the fenced code blocks in its lines, in order, repeats included."""
        return [lang for line, lang in self.fences if self.start <= line < self.end]
