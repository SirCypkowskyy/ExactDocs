"""Where a Markdown text holds code: a directive there is an example, not a directive."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from markdown_it import MarkdownIt

from exactdocs.ingestion.constants._docfx import BACKTICKS, BLANK_LINE

_markdown = MarkdownIt("commonmark")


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
        lines = [0]
        for line in text.splitlines(keepends=True):
            lines.append(lines[-1] + len(line))
        last = len(lines) - 1
        blocks = sorted(
            (lines[min(token.map[0], last)], lines[min(token.map[1], last)])
            for token in _markdown.parse(text)
            if token.type in {"fence", "code_block"} and token.map
        )
        found = cls(starts=[s for s, _ in blocks], ends=[e for _, e in blocks])
        spans = sorted([*blocks, *_inline(text, found)])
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


def _inline(text: str, blocks: CodeSpans) -> list[tuple[int, int]]:
    """Find the inline code: a run of backticks up to the next run as long, in one paragraph.

    Args:
        text: The Markdown text.
        blocks: Its code blocks, whose backticks do not count.

    Returns:
        ``(start, end)`` of each inline code.
    """
    runs = [m.span() for m in BACKTICKS.finditer(text) if not blocks.holds(m.start())]
    breaks = sorted([*(m.start() for m in BLANK_LINE.finditer(text)), *blocks.starts])
    closing: list[int | None] = [None] * len(runs)
    later: dict[tuple[int, int], int] = {}
    for index in range(len(runs) - 1, -1, -1):
        start, end = runs[index]
        key = (bisect_right(breaks, start), end - start)
        closing[index] = later.get(key)
        later[key] = index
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
