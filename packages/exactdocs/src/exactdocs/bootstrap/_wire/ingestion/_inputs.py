"""What the import pipeline gives ``import_job`` besides adapters: limits, extras and a chunker."""

from exactdocs.bootstrap.connections import CatalogAndRetrievalForIngestion
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion import ImportExtras, ImportLimits
from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.ports.driven import RepositoryFiles


def import_limits(settings: Settings) -> ImportLimits:
    """Return the import limits and batch size the instance is configured with.

    Args:
        settings: Runtime configuration.

    Returns:
        The limits every import keeps to.
    """
    return ImportLimits(
        max_article_bytes=settings.max_article_bytes,
        max_import_bytes=settings.max_import_bytes,
        max_image_bytes=settings.max_image_bytes,
        max_images_bytes=settings.max_images_bytes,
        batch_files=settings.import_batch_files,
    )


def import_extras(
    providers: CatalogAndRetrievalForIngestion, files: RepositoryFiles | None
) -> ImportExtras:
    """Return what keeps instruction files and logos: retrieval's guidance, the catalog's logos.

    Args:
        providers: Catalog and retrieval bridges.
        files: Reads instruction files and logo candidates.

    Returns:
        The extras every import gets.
    """
    return ImportExtras(
        files=files, guidance=providers.retrieval.guidance, logos=providers.catalog.logos
    )


def default_chunker() -> MarkdownChunker:
    """Return the chunker an import cuts articles with when the app is given none.

    Returns:
        The Markdown chunker.
    """
    return MarkdownChunker()
