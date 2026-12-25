"""The search backend: FTS5, ranked as on SQLite."""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Engine, Statement
from exactdocs.retrieval.adapters.driven.libsql_index._queries import placeholders, tag_condition
from exactdocs.retrieval.adapters.driven.libsql_index._rows import fts_values, held_versions
from exactdocs.retrieval.adapters.driven.sqlite_fts import fts_match
from exactdocs.retrieval.constants import FTS5_TABLE, FTS_COLUMNS, FTS_NAMES, FTS_WEIGHTS
from exactdocs.retrieval.constants._embedded import (
    LIBSQL_BACKEND,
    LIBSQL_COUNT,
    LIBSQL_DEFAULT_PREFIX,
    LIBSQL_HELD,
    LIBSQL_SEARCH,
    LIBSQL_SEARCH_COLUMNS,
    LIBSQL_SEARCH_COPY,
    LIBSQL_SEARCH_DELETE,
    LIBSQL_SEARCH_NEXT,
    LIBSQL_SEARCH_OLD,
    LIBSQL_SEARCH_PUT,
    LIBSQL_SEARCH_SWAP,
    LIBSQL_SEARCH_TABLES,
)
from exactdocs.retrieval.constants._indexes import REBUILD_BATCH
from exactdocs.retrieval.models import (
    BackendHit,
    ChunkId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibsqlSearchBackend:
    """Implements ``ports.driven.SearchBackend`` with FTS5 in libSQL, ranked as on SQLite."""

    engine: Engine = field(repr=False)
    """The server or the local file."""
    prefix: str = LIBSQL_DEFAULT_PREFIX
    """What every table name starts with."""
    name: str = LIBSQL_BACKEND
    """The registered name."""

    @property
    def _tables(self) -> dict[str, str]:
        """The table names the SQL templates take: ``entries`` and ``fts``."""
        return {"entries": f"{self.prefix}_search_entries", "fts": f"{self.prefix}_search"}

    @property
    def _shaped(self) -> dict[str, str]:
        """The table names and the FTS5 table's shape (``FTS_COLUMNS``) the SQL templates take."""
        return self._tables | {
            "fts5": FTS5_TABLE,
            "columns": FTS_NAMES,
            "weights": FTS_WEIGHTS,
            "marks": placeholders(len(FTS_COLUMNS)),
        }

    async def open(self) -> None:
        """Connect and create the tables if they are not there (FTS5 is checked by that)."""
        await self.engine.open()
        await self.engine.run(
            [(sql.format(**self._shaped), ()) for sql in LIBSQL_SEARCH_TABLES], atomic=True
        )
        await self._reshape()

    async def _reshape(self) -> None:
        """Rebuild an FTS5 table an older build made with other columns (#732), from its rows.

        Every format holds the heading, path and text as written, so the other columns are
        computed from them again; ExactDocs' database is not read. ``REBUILD_BATCH`` rows at a
        time go into ``<fts>_next``, which then takes the old table's place in one transaction.
        """
        names = self._shaped
        (found,) = await self.engine.run(
            [(LIBSQL_SEARCH_COLUMNS.format(**names), ())], atomic=False
        )
        if [name for (name,) in found] == [name for name, _ in FTS_COLUMNS]:
            return
        # shortcut: one process at a time; entries another one puts during the copy are missed
        # (the drift check names them, `exactdocs index rebuild` writes them), and its second
        # swap fails this open. Lock the table if several processes upgrade one server at once.
        await self.engine.run(
            [(sql.format(**names), ()) for sql in LIBSQL_SEARCH_NEXT], atomic=True
        )
        page, copy = LIBSQL_SEARCH_OLD.format(**names), LIBSQL_SEARCH_COPY.format(**names)
        after = 0
        while True:
            (rows,) = await self.engine.run([(page, [after, REBUILD_BATCH])], atomic=False)
            if not rows:
                break
            # `path` is the ancestors joined by " / ", so splitting it gives `fts_row` back its text
            copied = [
                (
                    copy,
                    [
                        rowid,
                        *fts_values([*path.split(" / "), heading] if path else [heading], text),
                    ],
                )
                for rowid, heading, path, text in rows
            ]
            await self.engine.run(copied, atomic=True)
            after = rows[-1][0]
        await self.engine.run(
            [(sql.format(**names), ()) for sql in LIBSQL_SEARCH_SWAP], atomic=True
        )

    async def close(self) -> None:
        """Release the connection."""
        await self.engine.close()

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries and their FTS5 rows, in one transaction.

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        upsert, index = (sql.format(**self._shaped) for sql in LIBSQL_SEARCH_PUT)
        statements: list[Statement] = []
        for e in entries:
            tags = json.dumps(list(e.tags))
            fts = fts_values(e.heading_path, e.content)
            statements.extend(
                [
                    (upsert, (manifest.manifest_id, e.chunk_id, e.library, tags)),
                    (index, (manifest.manifest_id, e.chunk_id, *fts)),
                ]
            )
        await self.engine.run(statements, atomic=True)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries and FTS5 rows.

        Args:
            manifest_ids: The versions.
        """
        ids = sorted(set(manifest_ids))
        if not ids:
            return
        names = {**self._tables, "ids": placeholders(len(ids))}
        await self.engine.run(
            [(sql.format(**names), ids) for sql in LIBSQL_SEARCH_DELETE], atomic=True
        )

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions held, with their entry counts.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.
        """
        where, args = ("WHERE library = ?", [library]) if library is not None else ("", [])
        sql = LIBSQL_HELD.format(table=self._tables["entries"], where=where)
        (rows,) = await self.engine.run([(sql, args)], atomic=False)
        return held_versions(rows)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries with FTS5's ``bm25()``, weighted as ExactDocs' SQLite index.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        ids = list(dict.fromkeys(manifest_ids))
        if not ids or not query.terms or limit <= 0:
            return []
        tags, tag_args = tag_condition(tag_filter)
        sql = LIBSQL_SEARCH.format(**self._shaped, ids=placeholders(len(ids)), tags=tags)
        (rows,) = await self.engine.run(
            [(sql, [fts_match(query.terms), *ids, *tag_args, limit])], atomic=False
        )
        return [BackendHit(manifest_id=m, chunk_id=ChunkId(c), score=float(s)) for m, c, s in rows]

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching entries of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID; zeros left out.
        """
        ids = list(dict.fromkeys(manifest_ids))
        if not ids or not query.terms:
            return {}
        tags, tag_args = tag_condition(tag_filter)
        sql = LIBSQL_COUNT.format(**self._tables, ids=placeholders(len(ids)), tags=tags)
        (rows,) = await self.engine.run(
            [(sql, [fts_match(query.terms), *ids, *tag_args])], atomic=False
        )
        return {m: int(n) for m, n in rows}
