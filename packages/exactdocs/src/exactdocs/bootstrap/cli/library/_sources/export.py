"""Fetch each library and write a sources file or stream it to stdout."""

import json
import os
import sys
from dataclasses import replace
from http import HTTPStatus
from pathlib import Path
from typing import Any

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ApiError,
    printable,
)
from exactdocs.bootstrap.cli.constants import UNFINISHED_IMPORTS
from exactdocs.bootstrap.cli.library._catalog import all_libraries, library_path
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._output import say, to_stderr
from exactdocs.bootstrap.cli.library._sources.document import sources_document
from exactdocs.bootstrap.cli.library._sources.entry import count, source_entry
from exactdocs.bootstrap.cli.library._sources.exported import ExportedLibrary
from exactdocs.ingestion.constants import MAX_SOURCES


async def _exported(api: ApiClient, library: str) -> ExportedLibrary | None:
    """Read one library's settings, versions, scheduled check and access, and write its entry.

    Args:
        api: The API client.
        library: The library ID.

    Returns:
        The library, or ``None`` when it was removed meanwhile.

    Raises:
        ApiError: The server refused a read other than with 404.
    """
    path = library_path(library)
    try:
        detail = await api.request("GET", path)
        schedule = await api.request("GET", f"{path}/auto-sync")
        access = await api.request("GET", f"{path}/access")
        unfinished = await api.request("GET", f"{path}/jobs", params=UNFINISHED_IMPORTS)
    except ApiError as exc:
        if exc.status == HTTPStatus.NOT_FOUND:  # removed since it was listed
            return None
        raise
    exported = source_entry(detail, schedule, private=access["private"])
    note = unfinished_note(exported, unfinished)
    return exported if note is None else replace(exported, notes=(*exported.notes, note))


def unfinished_note(exported: ExportedLibrary, unfinished: dict[str, Any]) -> str | None:
    """Note the imports still queued or running whose version the file may lack.

    An import of a ref the entry already declares (a branch being synced) is no reason.

    Args:
        exported: The library as exported.
        unfinished: ``GET .../jobs`` with ``UNFINISHED_IMPORTS``: a page and the total.

    Returns:
        The note, or ``None`` when every such import refreshes a declared ref.
    """
    declared = set(exported.entry["refs"]) if exported.entry is not None else set()
    jobs = unfinished["jobs"]
    missing = sorted({v for job in jobs if (v := job.get("version")) and v not in declared})
    if not missing and unfinished["total"] <= len(jobs):
        return None
    adding = f", adding {', '.join(map(json.dumps, missing))}" if missing else ""
    return (
        f"has {count(unfinished['total'], 'import')} queued or running{adding}: the versions "
        "they add may not be in this file; export again once they finish"
    )


def _refuse_existing(output: str | None, *, force: bool) -> None:
    """Refuse to replace a file before anything is read from the server.

    Args:
        output: The file to write; ``None``: stdout.
        force: Replace it when it exists.

    Raises:
        UsageError: It exists and ``force`` is not set.
    """
    if output is not None and not force and os.path.lexists(output):
        message = f"{printable(output)} already exists; pass --force to replace it"
        raise UsageError(message)


def _write_file(output: str, text: str, *, force: bool) -> None:
    """Write the sources file; without ``force`` only when it does not exist yet.

    Args:
        output: The file.
        text: Its content.
        force: Replace it when it exists.

    Raises:
        UsageError: It exists (created meanwhile) without ``force``, or cannot be written.
    """
    try:
        with Path(output).open("w" if force else "x", encoding="utf-8") as file:
            file.write(text)
    except FileExistsError:
        message = f"{printable(output)} already exists; pass --force to replace it"
        raise UsageError(message) from None
    except OSError as exc:
        message = f"cannot write {printable(output)} ({exc.__class__.__name__})"
        raise UsageError(message) from None


def _write_stdout(text: str) -> None:
    """Write the file to stdout as UTF-8, whatever the terminal's encoding.

    Args:
        text: The file.
    """
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:  # a text-only stream (tests, redirect_stdout to StringIO)
        sys.stdout.write(text)
        return
    sys.stdout.flush()
    buffer.write(text.encode("utf-8"))
    buffer.flush()


async def export_sources(api: ApiClient, *, output: str | None, force: bool) -> None:
    """Write the libraries the caller may see as a sources file, to stdout or ``output``.

    Each library's notes (private, left out) are comments in the file and go to stderr too.

    Args:
        api: The API client.
        output: The file to write; ``None``: stdout.
        force: Replace ``output`` when it exists.

    Raises:
        UsageError: More libraries than a sources file may declare (nothing is written).
    """
    _refuse_existing(output, force=force)
    exported = [
        found
        for listed in await all_libraries(api)
        if (found := await _exported(api, listed["id"])) is not None
    ]
    declared = sum(e.entry is not None for e in exported)
    if declared > MAX_SOURCES:
        message = (
            f"{declared} libraries to export, but a sources file declares at most {MAX_SOURCES}; "
            "nothing was written (an API token limited to some libraries exports only those)"
        )
        raise UsageError(message)
    text = sources_document(exported)
    for item in sorted(exported, key=lambda e: (e.library.lower(), e.library)):
        for note in item.notes:
            to_stderr(f"{item.library} {note}")
    if output is None:
        _write_stdout(text)
        return
    _write_file(output, text, force=force)
    say(f"Wrote {declared} of {len(exported)} libraries to {output}.")
