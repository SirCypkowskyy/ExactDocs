"""``Piece``: the sections that become one chunk."""

from dataclasses import dataclass

from exactdocs.ingestion.adapters.driven.markdown_chunker._section import Section


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows as lines come
class Piece:
    """Consecutive sections that become one chunk; named after the first."""

    sections: list[Section]
    """The sections, in document order."""
    size: int
    """Characters."""

    @property
    def first(self) -> Section:
        """The section the chunk is named after."""
        return self.sections[0]

    @property
    def opens_split_section(self) -> bool:
        """Whether it is the first part of a split section, which must start a chunk."""
        return self.first.split and not self.first.part

    def add(self, other: Piece) -> None:
        """Append another piece's sections to this one.

        Args:
            other: The piece that follows this one.
        """
        self.sections.extend(other.sections)
        self.size += other.size
