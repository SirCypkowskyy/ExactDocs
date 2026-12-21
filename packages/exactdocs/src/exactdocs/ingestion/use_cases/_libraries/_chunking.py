"""A library's chunking settings, from what a person or a sources file gave."""

from exactdocs.ingestion.dtos import ChunkingIn
from exactdocs.ingestion.models import ChunkingConfig


def chunking_of(wanted: ChunkingIn | None) -> ChunkingConfig | None:
    """Validate chunking settings sent at the boundary.

    Args:
        wanted: The settings, or None.

    Returns:
        The domain value, or None when none was sent.
    """
    if wanted is None:
        return None
    config = ChunkingConfig(
        split_depth=wanted.split_level,
        min_chars=wanted.min_chars,
        max_chars=wanted.max_chars,
        chunker=wanted.chunker,
    )
    config.refuse_sizes_above_section_bound()
    return config
