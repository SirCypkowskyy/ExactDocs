"""How much one import may read, and how many files each of its durable steps takes."""

from dataclasses import dataclass

from exactdocs.ingestion.constants._jobs import (
    DEFAULT_IMPORT_BATCH_FILES,
    DEFAULT_MAX_ARTICLE_BYTES,
    DEFAULT_MAX_IMAGE_BYTES,
    DEFAULT_MAX_IMAGES_BYTES,
    DEFAULT_MAX_IMPORT_BYTES,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportLimits:
    """The limits ``import_job`` gives the import; each defaults to the instance default."""

    max_article_bytes: int = DEFAULT_MAX_ARTICLE_BYTES
    """The most bytes one article may have."""
    max_import_bytes: int = DEFAULT_MAX_IMPORT_BYTES
    """The most bytes of text one import may take."""
    max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES
    """The most bytes one image may have."""
    max_images_bytes: int = DEFAULT_MAX_IMAGES_BYTES
    """The most bytes a version's images may add up to."""
    batch_files: int = DEFAULT_IMPORT_BATCH_FILES
    """Files parsed and chunked per durable step."""
