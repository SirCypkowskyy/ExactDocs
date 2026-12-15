"""Pick the space the configured model embeds into."""

from collections.abc import Sequence

from exactdocs.retrieval.models import EmbeddingSpace, SpaceState
from exactdocs.retrieval.use_cases._embedding._target import EmbeddingTarget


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
