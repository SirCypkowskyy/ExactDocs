"""The vector ranking of a search across libraries, or why there is none."""

from dataclasses import dataclass

from exactdocs.retrieval.models import FallbackReason, VectorHit


@dataclass(frozen=True, slots=True, kw_only=True)
class Nearest:
    """The vector ranking of a search across libraries, or why there is none."""

    hits: tuple[tuple[str, VectorHit], ...] = ()
    """``(manifest, hit)``, nearest first across the manifests searched."""
    reason: FallbackReason | None = None
    """Why the vectors could not be used; ``None`` when they were."""
    without: tuple[str, ...] = ()
    """Libraries left out of the vector ranking: AI is off for them, or their version is not
    embedded with the configured model yet."""
