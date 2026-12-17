"""Render ordered YAML entries with comments for omitted data."""

from collections.abc import Sequence

import yaml

from exactdocs.bootstrap.cli.client import printable
from exactdocs.bootstrap.cli.constants import SOURCES_EXPORT_HEADER
from exactdocs.bootstrap.cli.library._sources.dumper import ExportDumper
from exactdocs.bootstrap.cli.library._sources.exported import ExportedLibrary


def _comments(exported: ExportedLibrary) -> str:
    """Render a library's notes as comment lines, indented like a list item.

    Args:
        exported: The library.

    Returns:
        The lines; empty when there is no note.
    """
    return "".join(f"  # {printable(exported.library)} {note}\n" for note in exported.notes)


def sources_document(exported: Sequence[ExportedLibrary]) -> str:
    """Render a sources file: the libraries by ID, each with its notes as comments above it.

    Args:
        exported: The libraries.

    Returns:
        The YAML text, which ``read_sources`` and the JSON Schema accept.
    """
    ordered = sorted(exported, key=lambda e: (e.library.lower(), e.library))
    if not any(e.entry is not None for e in ordered):
        return (
            SOURCES_EXPORT_HEADER + "version: 1\nlibraries: []\n" + "".join(map(_comments, ordered))
        )
    parts = [SOURCES_EXPORT_HEADER, "version: 1\nlibraries:\n"]
    for item in ordered:
        parts.append(_comments(item))
        if item.entry is not None:
            text = yaml.dump(
                [item.entry],
                Dumper=ExportDumper,
                sort_keys=False,
                allow_unicode=True,
                width=1_000_000,
            )
            lines = text.splitlines(keepends=True)  # a blank line inside a text stays blank
            parts.append("".join(f"  {line}" if line.strip() else line for line in lines))
    return "".join(parts)
