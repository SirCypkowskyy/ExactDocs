"""What the images of one version may still take, and the images an import turned away."""

from dataclasses import dataclass, field

from exactdocs.ingestion.models import ImportedImage
from exactdocs.ingestion.use_cases._imports._missing import MissingImage
from exactdocs.ingestion.use_cases._imports._skips import Skip


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- spent on import
class ImageBudget:
    """What the images of one version may still take; the images turned away, with why."""

    per_image: int
    """The most bytes one image may have."""
    total: int
    """The most bytes the version's images may add up to."""
    count: int = 0
    """Images taken so far."""
    used: int = 0
    """Bytes the images taken so far add up to."""
    images: list[ImportedImage] = field(default_factory=list)
    """The images taken."""
    skipped: list[Skip | MissingImage] = field(default_factory=list)
    """The images turned away, with why."""
    absent: list[str] = field(default_factory=list)
    """Wanted paths the folder read did not have."""
