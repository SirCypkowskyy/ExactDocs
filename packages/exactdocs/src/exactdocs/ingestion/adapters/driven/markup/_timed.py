"""docutils stopping at the file's time limit: it looks at the time as it reads."""

from collections.abc import Callable
from typing import Any

from docutils import nodes
from docutils.parsers.rst.states import Inliner

from exactdocs.ingestion.models import check_time


def timed_lines(document: nodes.document) -> nodes.document:
    """Look at the time at every line: docutils' parsers tell the document each one they read.

    Args:
        document: The document to be parsed into.

    Returns:
        The same document.
    """
    document.note_source = _in_time(document.note_source)
    return document


def timed_inliner() -> Inliner:
    """Make docutils' inline parser, looking at the time at every piece of markup.

    Not a subclass: docutils takes its patterns' parts from the class itself, not its bases.

    Returns:
        The parser, for one document.
    """
    inliner = Inliner()
    inliner.dispatch = {start: _in_time(read) for start, read in inliner.dispatch.items()}  # ty: ignore[invalid-assignment]
    return inliner


def _in_time(read: Callable[..., Any]) -> Callable[..., Any]:
    """Look at the time before a function of docutils runs.

    Args:
        read: The function.

    Returns:
        One that looks at the time first.
    """

    def timed(*given: object) -> object:
        """Look at the time, then run the function.

        Args:
            *given: What docutils passes.

        Returns:
            What ``read`` returns.
        """
        check_time()
        return read(*given)

    return timed
