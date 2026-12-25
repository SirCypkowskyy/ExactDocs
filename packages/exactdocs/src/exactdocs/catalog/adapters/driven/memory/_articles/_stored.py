"""``InMemoryStoredArticles``: stored articles found by what they were imported from."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.catalog.adapters.driven.memory._manifests import InMemoryManifestRepository
from exactdocs.catalog.models import LibraryId, StoredArticle, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryStoredArticles:
    """Implements ``ports.driven.StoredArticleFinder`` on an ``InMemoryManifestRepository``."""

    repository: InMemoryManifestRepository
    """The manifests and their texts."""

    async def find_articles(
        self,
        library_id: LibraryId,
        ref: VersionRef | None,
        content_version: int,
        files: Collection[tuple[str, str]],
    ) -> Sequence[StoredArticle]:
        """Return the first entry of the library's manifests stored for each file.

        Args:
            library_id: The library.
            ref: The version being imported, looked in first; ``None``: none.
            content_version: The parser version the texts must be stored by.
            files: The files, as ``(path, blob SHA)``.

        Returns:
            One stored article per file found.
        """
        del ref  # an optimisation of the SQL lookup: any manifest gives the same article
        wanted, found = set(files), {}
        for manifest in self.repository.manifests.values():
            if manifest.library != library_id:
                continue
            for entry in manifest.entries:
                key = (entry.path, entry.blob_sha)
                if key in wanted and entry.content_version == content_version:
                    found.setdefault(
                        key,
                        StoredArticle(
                            manifest_id=manifest.id,
                            commit_sha=manifest.commit_sha,
                            entry=entry,
                            content=self.repository.contents[entry.content_key],
                        ),
                    )
        return list(found.values())
