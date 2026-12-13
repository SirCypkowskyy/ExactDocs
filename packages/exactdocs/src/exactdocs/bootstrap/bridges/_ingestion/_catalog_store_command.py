"""The catalog's store command for an imported version."""

from exactdocs.bootstrap.bridges._ingestion._catalog_tag_sources import tag_sources
from exactdocs.catalog.dtos import (
    ArticleIn,
    ImageIn,
    InstructionFileIn,
    RenameIn,
    StoreManifestCommand,
)
from exactdocs.catalog.dtos import RefKind as CatalogRefKind
from exactdocs.catalog.dtos import VersionOrigin as CatalogVersionOrigin
from exactdocs.ingestion.constants import PARSER_VERSION
from exactdocs.ingestion.models import ImportedVersion


def store_command(version: ImportedVersion) -> StoreManifestCommand:
    """Build the catalog's command (validates every article: off the event loop).

    Args:
        version: The imported version.

    Returns:
        The command.
    """
    return StoreManifestCommand(
        library=version.library,
        ref=version.ref,
        kind=CatalogRefKind(version.kind.value),
        commit_sha=version.commit_sha,
        must_exist=version.refresh,
        origin=CatalogVersionOrigin(version.origin.value),
        renamed_from=version.renamed_from,
        renames=[
            RenameIn(
                from_ref=version.renamed_from,
                old_path=r.old_path,
                new_path=r.new_path,
                similarity=r.similarity,
            )
            for r in version.renames
            if version.renamed_from is not None
        ],
        articles=[
            ArticleIn(
                path=a.path,
                blob_sha=a.blob_sha,
                content_version=PARSER_VERSION,
                title=a.title,
                tags=list(a.imported.tags),
                tag_sources=tag_sources(a.imported),
                front_matter=a.front_matter,
                content=a.content,
            )
            for a in version.articles
        ],
        images=[
            ImageIn(path=i.path, blob_sha=i.blob_sha, content_type=i.content_type, data=i.data)  # ty: ignore[invalid-argument-type]
            for i in version.images
        ],
        instructions=[
            InstructionFileIn(path=i.path, content=i.content) for i in version.instructions
        ],
    )
