"""Where a Markdown text holds code: a directive there is an example, not a directive."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.constants._chunker import BACKTICKS, CELL_END, LINE_END
from exactdocs.ingestion.models import commonmark_parser

# Blocks only: `_inline` finds the inline code.
_markdown = commonmark_parser(tables=True, inline=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class CodeSpans:
    """The code of one text: fenced and indented blocks, and inline code."""

    starts: Sequence[int]
    """Where each span starts, in order; spans do not overlap."""
    ends: Sequence[int]
    """Where each span ends."""

    @classmethod
    def of(cls, text: str) -> CodeSpans:
        """Find the code of a text, in time linear in its length.

        Args:
            text: The Markdown text.

        Returns:
            Its code spans.
        """
        lines = [0, *(m.end() for m in LINE_END.finditer(text)), len(text)]
        last = len(lines) - 1
        tokens = [(token, token.map) for token in _markdown.parse(text) if token.map]
        blocks = sorted(
            (lines[min(place[0], last)], lines[min(place[1], last)])
            for token, place in tokens
            if token.type in {"fence", "code_block"}
        )
        found = cls(starts=[s for s, _ in blocks], ends=[e for _, e in blocks])
        starts = {lines[min(place[0], last)] for _, place in tokens}
        starts.update(
            pipe.end()
            for token, place in tokens
            if token.type == "tr_open"
            for pipe in CELL_END.finditer(text, lines[place[0]], lines[min(place[1], last)])
        )
        spans = sorted([*blocks, *found._inline(text, sorted(starts))])
        return cls(starts=[s for s, _ in spans], ends=[e for _, e in spans])

    def holds(self, position: int) -> bool:
        """Tell whether a position is inside code.

        Args:
            position: An offset in the text.

        Returns:
            True inside a span.
        """
        place = bisect_right(self.starts, position) - 1
        return place >= 0 and position < self.ends[place]

    def _inline(self, text: str, breaks: Sequence[int]) -> list[tuple[int, int]]:
        """Find the inline code: a run of backticks up to the next run as long, in one block.

        ``self`` holds the code blocks of the text, whose backticks do not count.

        Args:
            text: The Markdown text.
            breaks: Where its blocks start, in order: a paragraph, a list item, a table cell...

        Returns:
            ``(start, end)`` of each inline code.
        """
        runs = [m.span() for m in BACKTICKS.finditer(text) if not self.holds(m.start())]
        closing: list[int | None] = [None] * len(runs)
        later: dict[tuple[int, int], int] = {}
        for index in range(len(runs) - 1, -1, -1):
            start, end = runs[index]
            unescaped = start
            while unescaped and text[unescaped - 1] == "\\":
                unescaped -= 1
            escaped = (start - unescaped) % 2  # opens no code; what is left of the run may
            block = bisect_right(breaks, start)
            closing[index] = later.get((block, end - start - escaped))
            later[block, end - start] = index
        spans = []
        index = 0
        while index < len(runs):
            close = closing[index]
            if close is None:
                index += 1
                continue
            spans.append((runs[index][0], runs[close][1]))
            index = close + 1
        return spans
