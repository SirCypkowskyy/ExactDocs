"""The tag filter of the entries list, written for each database dialect."""

import json
from typing import Literal

from sqlalchemy import text
from sqlalchemy.sql.elements import TextClause

from exactdocs.catalog.models import TagMatch, TagSelection

type TagDialect = Literal["sqlite", "postgresql"]
"""A database the tag filter is written for, by SQLAlchemy's name for its dialect."""

# ponytail: a correlated json_each per row of the manifest, so a sparse tag on a huge manifest
# scans it all; upgrade to a catalog_manifest_entry_tags(manifest_id, tag, path) side table.
_has_any_tag = {
    "sqlite": text(
        "EXISTS (SELECT 1 FROM json_each(catalog_manifest_entries.tags)"
        " WHERE value IN (SELECT value FROM json_each(:tags)))"
    ),
    "postgresql": text(
        "EXISTS (SELECT 1 FROM json_array_elements_text(catalog_manifest_entries.tags::json) t"
        " WHERE t IN (SELECT json_array_elements_text(CAST(:tags AS json))))"
    ),
}
_has_all_tags = {
    "sqlite": text(
        "NOT EXISTS (SELECT 1 FROM json_each(:tags)"
        " WHERE value NOT IN (SELECT value FROM json_each(catalog_manifest_entries.tags)))"
    ),
    "postgresql": text(
        "NOT EXISTS (SELECT 1 FROM json_array_elements_text(CAST(:tags AS json)) wanted"
        " WHERE wanted NOT IN"
        " (SELECT json_array_elements_text(catalog_manifest_entries.tags::json)))"
    ),
}


def tag_dialect(name: str) -> TagDialect:
    """Name the dialect to write the tag filter in, for an engine's dialect name.

    Args:
        name: The engine's dialect name.

    Returns:
        The same name, as a dialect the filter is written for.

    Raises:
        ValueError: The catalog has no tag filter for this database.
    """
    match name:
        case "sqlite" | "postgresql":
            return name
    raise ValueError(name)


def tag_condition(selection: TagSelection, dialect: TagDialect) -> TextClause:
    """Match the tags JSON list of the entry against the filter's, inside the database.

    Args:
        selection: The tags wanted and how they must match.
        dialect: The database the condition runs in.

    Returns:
        The condition, with the wanted tags bound.
    """
    condition = (_has_all_tags if selection.match is TagMatch.ALL else _has_any_tag)[dialect]
    return condition.bindparams(tags=json.dumps(sorted(selection.tags)))
