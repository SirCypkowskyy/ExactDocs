"""Conversions between the catalog's rows and its models, and the inserts that write them."""

import json
from datetime import UTC, datetime

from pydantic import TypeAdapter
from sqlalchemy import Row, Table, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._tables import library_versions
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    Library,
    LibraryId,
    LibrarySettings,
    Manifest,
    ManifestEntry,
    ManifestId,
    ManifestRename,
    ManualTag,
    RefKind,
    TagSources,
    Version,
    VersionOrigin,
    VersionRef,
)

settings_document = TypeAdapter(LibrarySettings)  # settings are stored as one JSON document


def iso(moment: datetime) -> str:
    """UTC ISO 8601, so stored timestamps compare as text.

    Args:
        moment: A timezone-aware time.

    Returns:
        The time in UTC, as ISO 8601 text.
    """
    return moment.astimezone(UTC).isoformat()


def as_entry(row: Row) -> ManifestEntry:
    """Read an entry row; the imported tags are ``tags`` unless manual tags were added.

    Args:
        row: A row of the entries table.

    Returns:
        The entry.
    """
    imported = row.tags if row.imported_tags is None else row.imported_tags
    return ManifestEntry(
        path=row.path,
        blob_sha=row.blob_sha,
        content_version=row.content_version,
        title=row.title,
        tags=tuple(json.loads(imported)),
        front_matter=json.loads(row.front_matter),
        size=row.size,
        manual_tags=tuple(
            ManualTag(tag=t["tag"], path=t["path"]) for t in json.loads(row.manual_tags)
        ),
        sources=_sources(row),
    )


def _sources(row: Row) -> TagSources | None:
    """Read where an entry's imported tags come from; ``None`` when that was not recorded.

    Args:
        row: A row of the entries table.

    Returns:
        The sources, or ``None`` for a row stored before they were (both columns NULL).
    """
    if row.front_matter_tags is None and row.rule_tags is None:
        return None
    return TagSources(
        front_matter=tuple(json.loads(row.front_matter_tags or "[]")),
        rules=tuple(json.loads(row.rule_tags or "[]")),
    )


def tag_columns(entry: ManifestEntry) -> dict[str, str | None]:
    """Return the tag columns of an entry row (see the table).

    Args:
        entry: The entry.

    Returns:
        ``tags`` (every tag), ``manual_tags`` (JSON), ``imported_tags`` (only with manual tags),
        and ``front_matter_tags`` and ``rule_tags`` (NULL when the sources are not known).
    """
    sources = entry.sources
    return {
        "tags": json.dumps(entry.all_tags),
        "manual_tags": json.dumps([{"tag": t.tag, "path": t.path} for t in entry.manual_tags]),
        "imported_tags": json.dumps(entry.tags) if entry.manual_tags else None,
        "front_matter_tags": None if sources is None else json.dumps(sources.front_matter),
        "rule_tags": None if sources is None else json.dumps(sources.rules),
    }


def conflict_insert(
    bind: AsyncConnection | AsyncEngine, table: Table
) -> sqlite.Insert | postgresql.Insert:
    """Return an ``INSERT`` that takes ``ON CONFLICT`` clauses, in the database's dialect.

    Args:
        bind: Where the statement runs (SQLite or PostgreSQL).
        table: The table to insert into.

    Returns:
        The statement; both dialects spell ``on_conflict_do_update``/``_nothing`` alike.
    """
    if bind.dialect.name == "postgresql":
        return postgres_insert(table)
    return sqlite_insert(table)


def as_rename(row: Row) -> ManifestRename:
    """Read a rename row.

    Args:
        row: A row of the renames table.

    Returns:
        The rename.
    """
    return ManifestRename(
        from_ref=VersionRef(row.from_ref),
        old_path=row.old_path,
        new_path=row.new_path,
        similarity=row.similarity,
    )


def as_manifest(row: Row) -> Manifest:
    """Read a manifest row, without its entries.

    Args:
        row: A row of the manifests table.

    Returns:
        The manifest.
    """
    return Manifest(
        id=ManifestId(row.id),
        library=LibraryId(row.library_id),
        ref=VersionRef(row.ref),
        kind=RefKind(row.kind),
        commit_sha=row.commit_sha,
        created_at=datetime.fromisoformat(row.created_at),
        state=ManifestState(row.state),
        superseded_at=(datetime.fromisoformat(row.superseded_at) if row.superseded_at else None),
        origin=origin(row.origin),
        renamed_from=None if row.renamed_from is None else VersionRef(row.renamed_from),
    )


async def stored_version(connection: AsyncConnection, manifest: Row) -> Version:
    """Read the version a manifest row belongs to.

    Args:
        connection: The open connection.
        manifest: A row of the manifests table.

    Returns:
        The version as stored.
    """
    row = (
        await connection.execute(
            select(library_versions).where(
                library_versions.c.library_id == manifest.library_id,
                library_versions.c.ref == manifest.ref,
            )
        )
    ).one()
    return Version(
        ref=VersionRef(row.ref),
        kind=RefKind(row.kind),
        commit_sha=row.commit_sha,
        imported_at=datetime.fromisoformat(row.imported_at),
        origin=origin(row.origin),
    )


def origin(stored: str) -> VersionOrigin:
    """Read a stored origin; an unknown one (a newer release) counts as ``manual``: kept.

    Args:
        stored: The stored value.

    Returns:
        The origin.
    """
    try:
        return VersionOrigin(stored)
    except ValueError:
        return VersionOrigin.MANUAL


def library_values(library: Library) -> dict[str, str | bool | None]:
    """Return the columns of a library row that ``add`` and ``save`` write.

    Args:
        library: The library.

    Returns:
        The values by column; the pin and the rules are not among them.
    """
    return {
        "title": library.title,
        "description": library.description,
        "source_url": library.source_url,
        "host": library.host.value,
        "default_branch": None if library.default_branch is None else library.default_branch.value,
        "settings": settings_document.dump_json(library.settings).decode(),
        "title_edited": library.title_edited,
        "description_edited": library.description_edited,
    }


async def insert_versions(connection: AsyncConnection, library: Library) -> None:
    """Add the library's versions; rows that exist are left alone (insert or ignore).

    Args:
        connection: The open transaction.
        library: The library with its versions.
    """
    if library.versions:
        await connection.execute(
            conflict_insert(connection, library_versions).on_conflict_do_nothing(),
            [
                {
                    "library_id": library.id.value,
                    "ref": v.ref.value,
                    "kind": v.kind.value,
                    "commit_sha": v.commit_sha,
                    "imported_at": v.imported_at.isoformat(),
                    "origin": v.origin.value,
                }
                for v in library.versions
            ],
        )
