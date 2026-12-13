from exactdocs.retrieval.constants import POINTER_TEXT, SECTION_FRAMING_CHARS
from exactdocs.retrieval.dtos import DocSectionOut


def section_cost(section: DocSectionOut) -> int:
    """Characters a section takes in the payload: its parts plus the fixed framing.

    Args:
        section: The section.

    Returns:
        Its size in characters.
    """
    pointer = len(POINTER_TEXT) if section.too_large else 0
    return (
        SECTION_FRAMING_CHARS
        + len(section.title)
        + len(section.source)
        + len(section.chunk_id)
        + len(section.content)
        + pointer
    )
