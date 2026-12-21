"""An article of one parse-and-chunk step of an import, with the images it references."""

from dataclasses import dataclass

from exactdocs.ingestion.models import ImportedArticle


@dataclass(frozen=True, slots=True, kw_only=True)
class BatchArticle:
    """An article of a step, with the images it references."""

    imported: ImportedArticle
    """The article."""
    images: tuple[str, ...]
    """The repository paths of the images it references."""
