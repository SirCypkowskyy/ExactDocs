"""The text a chunk is embedded from."""

from exactdocs.retrieval.constants._spending import HEADING_SEPARATOR
from exactdocs.retrieval.models import EmbeddingSource


def embedding_text(title: str, source: EmbeddingSource) -> str:
    """Write the text a chunk is embedded from (input format 1).

    The article title, then the heading path, then a blank line and the chunk's text; an empty
    title or path is left out.

    Args:
        title: The article's title.
        source: The chunk.

    Returns:
        The text sent to the embedding model.
    """
    head = [part for part in (title.strip(), HEADING_SEPARATOR.join(source.heading_path)) if part]
    return "\n".join(head) + "\n\n" + source.content if head else source.content
