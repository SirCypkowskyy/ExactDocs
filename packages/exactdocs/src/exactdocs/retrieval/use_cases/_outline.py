"""Build the heading tree of an article from its sections."""

from collections.abc import Sequence

from exactdocs.retrieval.models import Outline, OutlineEntry, OutlineNode, SectionRef


def outline(sections: Sequence[SectionRef]) -> Outline:
    """Build the heading tree of an article from its sections, given in document order.

    Every heading a section records becomes a node pointing to that section: the one it starts
    with, and those the chunking config merged into it (``starts_chunk`` false). A section stored
    before heading records existed gives its own (last) heading only, so headings merged into it
    are missing until its library is re-chunked. Two headings with the same path are two sibling
    nodes; an ancestor heading no section records is a node without an entry.

    Args:
        sections: The article's sections, ordered by position.

    Returns:
        The tree, with the text before the first heading (if a chunk) apart as the preamble.
    """
    preamble = next((s for s in sections if not s.heading_path), None)
    headings = [h for s in sections for h in _outline_headings(s)]
    return Outline(preamble=preamble, sections=_outline_nodes(headings, 0))


type _Heading = tuple[tuple[str, ...], OutlineEntry]
"""A heading path and where the heading is."""


def _outline_headings(section: SectionRef) -> list[_Heading]:
    """List the headings a section holds, in order, each with where it is.

    Args:
        section: One section of the article.

    Returns:
        Its recorded headings, or its own heading when none were recorded (none for a preamble).
    """
    if section.headings is None:
        if not section.heading_path:
            return []
        entry = OutlineEntry(chunk_id=section.chunk_id, anchor=section.anchor, starts_chunk=True)
        return [(section.heading_path, entry)]
    return [
        (
            h.heading_path,
            OutlineEntry(chunk_id=section.chunk_id, anchor=h.anchor, starts_chunk=h.starts_chunk),
        )
        for h in section.headings
        if h.heading_path
    ]


def _outline_nodes(headings: Sequence[_Heading], depth: int) -> tuple[OutlineNode, ...]:
    """Group headings whose paths are all longer than ``depth`` into nodes at ``depth``.

    Args:
        headings: Consecutive headings in document order, each deeper than ``depth``.
        depth: The index of the heading in each heading path that names the nodes.

    Returns:
        One node per heading at ``depth``, each with the deeper headings that follow it.
    """
    nodes: list[OutlineNode] = []
    start = 0
    while start < len(headings):
        path, entry = headings[start]
        prefix = path[: depth + 1]
        own = entry if len(path) == depth + 1 else None
        end = start + 1
        while (
            end < len(headings)
            and len(headings[end][0]) > depth + 1
            and headings[end][0][: depth + 1] == prefix
        ):
            end += 1
        below = headings[start + 1 if own else start : end]
        nodes.append(
            OutlineNode(heading=prefix[-1], entry=own, children=_outline_nodes(below, depth + 1))
        )
        start = end
    return tuple(nodes)
