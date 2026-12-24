"""``InMemoryManifestCopier``: a version's active manifest copied into a pending one."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from exactdocs.catalog.adapters.driven.memory._manifests._light import light
from exactdocs.catalog.adapters.driven.memory._manifests._repository import (
    InMemoryManifestRepository,
)
from exactdocs.catalog.errors import StoredContentOutdatedError
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import LibraryId, Manifest, ManifestId, StoredArticle, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryManifestCopier:
    """Implements ``ports.driven.ManifestCopier`` on an ``InMemoryManifestRepository``."""

    repository: InMemoryManifestRepository
    """The manifests and their texts."""

    async def copy_active(
        self,
        library_id: LibraryId,
        ref: VersionRef,
        new_id: ManifestId,
        *,
        at: datetime,
        content_version: int,
    ) -> tuple[Manifest, Sequence[StoredArticle]] | None:
        """Store a pending copy of the active manifest; see the port.

        Args:
            library_id: The library.
            ref: The exact ref.
            new_id: The copy's ID.
            at: The copy's creation time.
            content_version: The parser version the texts must be stored by.

        Returns:
            The copy and its articles, or ``None``.

        Raises:
            StoredContentOutdatedError: An entry was stored by another parser version.
        """
        found = next(
            (
                m
                for m in self.repository.manifests.values()
                if (m.library, m.ref, m.state) == (library_id, ref, ManifestState.ACTIVE)
            ),
            None,
        )
        if found is None:
            return None
        if any(e.content_version != content_version for e in found.entries):
            raise StoredContentOutdatedError(str(library_id), str(ref))
        copy = replace(
            found, id=new_id, created_at=at, state=ManifestState.PENDING, superseded_at=None
        )
        self.repository.manifests[new_id] = copy
        return light(copy), tuple(
            StoredArticle(
                manifest_id=new_id,
                commit_sha=copy.commit_sha,
                entry=e,
                content=self.repository.contents[e.content_key],
            )
            for e in copy.entries
        )
