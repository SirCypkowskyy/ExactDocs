"""``ScannedEntries``: an entry search that reads every entry and sorts in memory (for tests)."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.constants import SCAN_PAGE
from exactdocs.catalog.models import ManifestEntry, ManifestId, TagSelection
from exactdocs.catalog.ports.driven import ManifestRepository
from exactdocs_kernel import Sort, SortValue, is_after


@dataclass(frozen=True, slots=True, kw_only=True)
class ScannedEntries:
    """The default ``entry_search`` of ``build``: reads every entry and sorts them in memory."""

    manifests: ManifestRepository
    """Where the entries are read from."""

    async def _all(
        self, manifest_id: ManifestId, prefix: str, tags: TagSelection, text: str | None
    ) -> list[ManifestEntry]:
        """Read the entries that pass the filters.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.

        Returns:
            The entries, sorted by path.
        """
        found: list[ManifestEntry] = []
        after: str | None = None
        needle = text.lower() if text else None
        while page := await self.manifests.list_entries(
            manifest_id, prefix=prefix, tags=tags, after=after, limit=SCAN_PAGE
        ):
            found += [
                e
                for e in page
                if needle is None or needle in e.path.lower() or needle in e.title.lower()
            ]
            after = page[-1].path
        return found

    async def search(
        self,
        manifest_id: ManifestId,
        *,
        prefix: str,
        tags: TagSelection,
        text: str | None,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> Sequence[ManifestEntry]:
        """Return up to ``limit`` filtered entries in ``sort`` order, after the ``after`` key.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.
            sort: The order.
            after: The sort value and path of the last entry of the previous page.
            limit: The most entries returned.
            offset: How many of the entries in order (after ``after``) to skip first.

        Returns:
            The entries in order.
        """

        def value(entry: ManifestEntry) -> SortValue:
            """Return the entry's value of the sort field.

            Args:
                entry: The entry.

            Returns:
                Its path, lower-cased title or size.
            """
            return {"path": entry.path, "title": entry.title.lower(), "size": entry.size}[
                sort.field
            ]

        ordered = sorted(
            await self._all(manifest_id, prefix, tags, text),
            key=lambda e: (value(e), e.path),
            reverse=sort.descending,
        )
        if after is not None:
            ordered = [e for e in ordered if is_after((value(e), e.path), after, sort=sort)]
        return ordered[offset : offset + limit]

    async def count(
        self, manifest_id: ManifestId, *, prefix: str, tags: TagSelection, text: str | None
    ) -> int:
        """Count the entries that ``search`` pages over.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.

        Returns:
            How many entries match.
        """
        return len(await self._all(manifest_id, prefix, tags, text))
