"""``SqliteEntrySearch``: a manifest's entries filtered, sorted and paged in the database."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._rows import as_entry
from exactdocs.catalog.adapters.driven.sqlite._tables import manifest_entries
from exactdocs.catalog.adapters.driven.sqlite._tags import tag_condition, tag_dialect
from exactdocs.catalog.models import ManifestEntry, ManifestId, TagSelection
from exactdocs_kernel import Sort, SortValue, like_pattern


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteEntrySearch:
    """Implements ``ports.driven.EntrySearch`` with SQLAlchemy Core on SQLite or PostgreSQL."""

    engine: AsyncEngine
    """The database holding the catalog's tables."""

    def _filtered(
        self, manifest_id: ManifestId, prefix: str, tags: TagSelection, text: str | None
    ) -> Select[Any]:
        """Build the query for a manifest's entries that pass the directory, tag and text filters.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.

        Returns:
            The query, selecting whole entries, without order or limit.
        """
        query = select(manifest_entries).where(manifest_entries.c.manifest_id == manifest_id)
        path = manifest_entries.c.path
        if prefix:
            query = query.where(
                or_(path == prefix, and_(path >= f"{prefix}/", path < f"{prefix}0"))
            )
        if tags.tags:
            query = query.where(tag_condition(tags, tag_dialect(self.engine.dialect.name)))
        if text:
            pattern = like_pattern(text)
            query = query.where(
                or_(
                    func.lower(path).like(pattern, escape="\\"),
                    func.lower(manifest_entries.c.title).like(pattern, escape="\\"),
                )
            )
        return query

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

        A keyset query: ``(sort value, path)`` compares as a row, in the sort's direction.
        Titles sort lower-cased and, on PostgreSQL, by code point, as Python compares str. An
        offset is the database's ``OFFSET`` over the same order.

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
        path = manifest_entries.c.path
        column: Any = {
            "path": path,
            "title": func.lower(manifest_entries.c.title),
            "size": manifest_entries.c.size,
        }[sort.field]
        if sort.field == "title" and self.engine.dialect.name == "postgresql":
            column = column.collate("C")
        query = self._filtered(manifest_id, prefix, tags, text)
        if after is not None:
            row = tuple_(column, path)
            bound = tuple_(*after)
            query = query.where(row < bound if sort.descending else row > bound)
        order = (column.desc(), path.desc()) if sort.descending else (column, path)
        query = query.order_by(*order).limit(limit)
        if offset:
            query = query.offset(offset)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return tuple(as_entry(row) for row in rows)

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
        query = select(func.count()).select_from(
            self._filtered(manifest_id, prefix, tags, text).subquery()
        )
        async with self.engine.connect() as connection:
            return (await connection.execute(query)).scalar_one()
