"""Pick the section of an article that a stale chunk became."""

from collections.abc import Sequence

from exactdocs.retrieval.models import Chunk, SectionRef


def _nearest(sections: Sequence[SectionRef], position: int) -> SectionRef | None:
    """Return the section nearest to ``position``; ``None`` when two are equally near.

    Args:
        sections: The candidate sections.
        position: The old chunk's position.

    Returns:
        The nearest section, or ``None``.
    """
    ranked = sorted(sections, key=lambda s: abs(s.position - position))
    if len(ranked) > 1 and abs(ranked[0].position - position) == abs(ranked[1].position - position):
        return None
    return ranked[0] if ranked else None


def pick(current: Sequence[SectionRef], was: Chunk, position: int) -> SectionRef | None:
    """Pick the section of ``current`` that ``was`` became, or ``None`` if unsure.

    In order: same headings and same text; same section (headings and occurrence: text edited);
    same text anywhere. Several equal candidates go to the nearest position, and a tie names no
    section: an ambiguous answer is better than a wrong ID. The occurrence alone is not trusted
    with the text unchecked, since an inserted duplicate heading shifts it onto another section.
    A section is ``(heading_path, occurrence_index)`` whether or not it is split into parts
    (#141): of the same section, the same part is picked, else its first part, which holds the
    heading. So a section that grows past the size bound and is split moves no other section.

    Known limit: if a duplicate heading is inserted above *and* the old section's text is
    edited too, the occurrence step lands on the inserted section. The match is then marked
    ``text_changed``, so the agent is told to re-check it.

    Args:
        current: The sections of the article in the active manifest.
        was: The stale chunk.
        position: Its position in the old article.

    Returns:
        The section, or ``None``.
    """
    same_headings = [s for s in current if s.heading_path == was.heading_path]
    same_text = [s for s in current if s.content_hash == was.content_hash]
    if both := [s for s in same_headings if s in same_text]:
        return _nearest(both, position)
    if section := [s for s in same_headings if s.occurrence_index == was.occurrence_index]:
        return next((s for s in section if s.part == was.part), section[0])
    return _nearest(same_text, position)
