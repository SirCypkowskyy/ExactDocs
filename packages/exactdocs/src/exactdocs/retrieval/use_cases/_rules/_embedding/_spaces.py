"""Pick the space in use and the text that gets embedded."""

from collections.abc import Sequence

from exactdocs.retrieval.constants import HEADING_SEPARATOR
from exactdocs.retrieval.models import EmbeddingSource, EmbeddingSpace, SpaceState
from exactdocs.retrieval.use_cases._rules._embedding._target import EmbeddingTarget


def current_space(
    target: EmbeddingTarget, spaces: Sequence[EmbeddingSpace]
) -> EmbeddingSpace | None:
    """Find the space the configured model embeds into and searches: the newest it made.

    Args:
        target: The configured model.
        spaces: Every space, oldest first.

    Returns:
        The newest space of the target that is not retired, or ``None``.
    """
    return next(
        (
            s
            for s in reversed(spaces)
            if s.state is not SpaceState.RETIRED and target.matches(s.spec)
        ),
        None,
    )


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
