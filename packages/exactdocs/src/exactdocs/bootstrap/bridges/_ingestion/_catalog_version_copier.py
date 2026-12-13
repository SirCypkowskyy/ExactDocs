"""Ingestion copies a version to another ref, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import CopyManifestCommand
from exactdocs.catalog.errors import StoredContentOutdatedError
from exactdocs.catalog.ports.driving import CopyManifest
from exactdocs.ingestion.errors import StoredTextOutdatedError
from exactdocs.ingestion.models import CopiedArticle, CopiedVersion, RefKind
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogVersionCopier:
    """Implements ``ingestion.ports.driven.VersionCopier`` using the catalog."""

    copy_manifest: CopyManifest
    """The catalog's copy of a version's active manifest."""

    async def copy(self, library: str, ref: str, *, content_version: int) -> CopiedVersion | None:
        """Copy the version's active manifest; ``None`` for an unknown or empty version.

        Args:
            library: The library ID.
            ref: The version.
            content_version: The parser version the stored texts must have been made with.

        Returns:
            The copy, or ``None``.

        Raises:
            StoredTextOutdatedError: The stored texts were made by an older parser.
        """
        try:
            copied = await self.copy_manifest(
                CopyManifestCommand(library=library, ref=ref, content_version=content_version)
            )
        except StoredContentOutdatedError as error:
            raise StoredTextOutdatedError(library, ref) from error
        except NotFoundError:
            return None
        return CopiedVersion(
            manifest_id=copied.manifest_id,
            kind=RefKind(copied.kind.value),
            commit_sha=copied.commit_sha,
            articles=tuple(
                CopiedArticle(
                    path=a.path,
                    blob_sha=a.blob_sha,
                    title=a.title,
                    front_matter=a.front_matter,
                    tags=tuple(a.tags),
                    content=a.content,
                )
                for a in copied.articles
            ),
        )
