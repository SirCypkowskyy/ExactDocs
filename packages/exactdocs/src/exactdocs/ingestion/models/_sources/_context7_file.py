"""How a repository's root ``context7.json`` is read and checked."""

import json
from collections.abc import Sequence
from typing import Any

from exactdocs.ingestion.constants import (
    CONTEXT7_MAX_BYTES,
    GLOB_CHARS,
    MAX_CONTEXT7_RULE_CHARS,
    MAX_CONTEXT7_RULES,
    MAX_PREVIOUS_VERSION_CHARS,
    MAX_PREVIOUS_VERSIONS,
    README_DESCRIPTION_MAX,
    README_TITLE_MAX,
)
from exactdocs.ingestion.errors import InvalidContext7Error, InvalidPathPatternError
from exactdocs.ingestion.models._sources._context7 import Context7Config, PreviousVersion
from exactdocs.ingestion.models._sources._git._refs import branch_name
from exactdocs.ingestion.models._sources._selection import PathSelection


def parse_context7(data: bytes) -> Context7Config:
    """Validate the bytes of a ``context7.json``; ``InvalidContext7Error`` says why it is unusable.

    Only the keys ExactDocs uses are read (``projectTitle``, ``description``, ``folders``,
    ``excludeFolders``, ``excludeFiles``, ``rules``, ``previousVersions``); any other key
    (``$schema``, ``url``, ...) is ignored. A known key of the wrong type, too many rules or
    versions, or a path ExactDocs would refuse makes the whole file unusable: half-applying a
    file would import something nobody asked for. A ``previousVersions`` entry that cannot be
    imported (no tag, or one git would not take as a ref name) only offers nothing: it is left
    out and named in ``notes``.

    Args:
        data: The file's bytes.

    Returns:
        The file's settings.

    Raises:
        InvalidContext7Error: The file is too big, not UTF-8 JSON, not an object, has too many
            or too long rules, or names a path ExactDocs refuses.
    """
    if len(data) > CONTEXT7_MAX_BYTES:
        reason = f"it is larger than {CONTEXT7_MAX_BYTES} bytes"
        raise InvalidContext7Error(reason)
    try:
        document = json.loads(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        reason = "it is not UTF-8"
        raise InvalidContext7Error(reason) from None
    except ValueError, RecursionError:
        reason = "it is not valid JSON"
        raise InvalidContext7Error(reason) from None
    if not isinstance(document, dict):
        reason = "it is not a JSON object"
        raise InvalidContext7Error(reason)
    folders = _c7_strings(document, "folders")
    exclude_folders = _c7_strings(document, "excludeFolders")
    exclude_files = _c7_strings(document, "excludeFiles")
    lines = (_c7_line(r, "rules") for r in _c7_strings(document, "rules"))
    rules = tuple(dict.fromkeys(r for r in lines if r))  # the limit counts distinct rules
    if len(rules) > MAX_CONTEXT7_RULES or any(len(r) > MAX_CONTEXT7_RULE_CHARS for r in rules):
        message = (
            f"rules: at most {MAX_CONTEXT7_RULES} of at most {MAX_CONTEXT7_RULE_CHARS} characters"
        )
        raise InvalidContext7Error(message)
    try:
        selection = context7_selection(folders, exclude_folders, exclude_files)
    except InvalidPathPatternError as error:
        reason = f"folders or excludes: {error}"
        raise InvalidContext7Error(reason) from None
    title = _c7_text(document, "projectTitle")
    description = _c7_text(document, "description")
    versions, notes = _c7_previous_versions(document.get("previousVersions"))
    return Context7Config(
        project_title=title[:README_TITLE_MAX].rstrip() if title else None,
        description=description[:README_DESCRIPTION_MAX].rstrip() if description else None,
        folders=folders,
        exclude_folders=exclude_folders,
        exclude_files=exclude_files,
        rules=rules,
        previous_versions=versions,
        selection=selection,
        notes=notes,
    )


def context7_selection(
    folders: Sequence[str], exclude_folders: Sequence[str], exclude_files: Sequence[str]
) -> PathSelection | None:
    """Translate context7's folder and file lists into a ``PathSelection``; ``None`` if all empty.

    As context7 reads them: a folder is a repository path and everything below it (``.`` is the
    whole repository). An excluded folder or file given by its bare name (``archive``,
    ``CHANGELOG.md``) is excluded wherever it is; one with a ``/`` (``./docs/internal``) only at
    that path. Entries with glob characters are taken as ``PathSelection`` patterns.

    Args:
        folders: The ``folders`` to import.
        exclude_folders: The ``excludeFolders``.
        exclude_files: The ``excludeFiles``.

    Returns:
        The selection.
    """
    if not (folders or exclude_folders or exclude_files):
        return None
    include = [] if any(_c7_root(f) for f in folders) else [_c7_folder(f) for f in folders]
    exclude = [_c7_exclude(f, folder=True) for f in exclude_folders] + [
        _c7_exclude(f, folder=False) for f in exclude_files
    ]
    return PathSelection.of(include, exclude)


def _c7_path(entry: str) -> tuple[str, bool]:
    """Strip ``./`` and ``/`` at the start (both mean the repository root) and ``/`` at the end.

    Also tell whether the entry is anchored at a path (it started at the root or has a ``/``).

    Args:
        entry: A folder or file entry.

    Returns:
        The cleaned entry, and whether it is anchored.
    """
    stripped = entry.strip()
    cleaned = stripped.removeprefix("./").lstrip("/").rstrip("/")
    return cleaned, stripped.startswith(("./", "/")) or "/" in cleaned


def _c7_root(folder: str) -> bool:
    """Tell whether a ``folders`` entry is the repository root.

    Args:
        folder: The entry.

    Returns:
        True for ``.``, ``./`` or ``/``.
    """
    return _c7_path(folder)[0] in {"", "."}


def _c7_folder(folder: str) -> str:
    """Turn a ``folders`` entry into an include pattern.

    Args:
        folder: The entry.

    Returns:
        The folder and everything below it, or the entry itself when it is a glob.
    """
    cleaned, _ = _c7_path(folder)
    return cleaned if GLOB_CHARS & set(cleaned) else f"{cleaned}/"


def _c7_exclude(entry: str, *, folder: bool) -> str:
    """Turn an ``excludeFolders`` or ``excludeFiles`` entry into an exclude pattern.

    Args:
        entry: The entry.
        folder: Whether it is a folder (everything below it goes too).

    Returns:
        The pattern: anywhere for a bare name, at that path for an anchored one.
    """
    cleaned, anchored = _c7_path(entry)
    if GLOB_CHARS & set(cleaned):
        return cleaned
    suffix = "/" if folder else ""
    return f"{cleaned}{suffix}" if anchored else f"**/{cleaned}{suffix}"


def _c7_strings(document: dict[str, Any], key: str) -> tuple[str, ...]:
    """Read a list of strings.

    Args:
        document: The parsed file.
        key: The key.

    Returns:
        The strings; empty when the key is absent.

    Raises:
        InvalidContext7Error: The value is not a list of strings.
    """
    value = document.get(key)
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        reason = f"{key} must be a list of strings"
        raise InvalidContext7Error(reason)
    return tuple(value)


def _c7_text(document: dict[str, Any], key: str) -> str | None:
    """Read a text, flattened to one line.

    Args:
        document: The parsed file.
        key: The key.

    Returns:
        The text; None when the key is absent or the text blank.

    Raises:
        InvalidContext7Error: The value is not a string.
    """
    value = document.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        reason = f"{key} must be a string"
        raise InvalidContext7Error(reason)
    return _c7_line(value, key) or None


def _c7_line(value: str, key: str) -> str:
    """Flatten to one line; a control or invisible formatting character makes the file unusable.

    Args:
        value: A text of the file.
        key: Its key, for the error.

    Returns:
        The text on one line.

    Raises:
        InvalidContext7Error: It has a control or invisible character.
    """
    line = " ".join(value.split())
    if not line.isprintable():
        reason = f"{key} has control or invisible characters"
        raise InvalidContext7Error(reason)
    return line


def _c7_previous_versions(value: object) -> tuple[tuple[PreviousVersion, ...], tuple[str, ...]]:
    """Return the importable entries and a note for each one that is left out.

    Args:
        value: The ``previousVersions`` value.

    Returns:
        The entries, one per tag, and the notes.

    Raises:
        InvalidContext7Error: It is not a list, or too long.
    """
    if value is None:
        return (), ()
    if not isinstance(value, list) or len(value) > MAX_PREVIOUS_VERSIONS:
        reason = (
            'previousVersions must be a list of {"tag": ..., "title": ...} objects, '
            f"at most {MAX_PREVIOUS_VERSIONS}"
        )
        raise InvalidContext7Error(reason)
    found: dict[str, PreviousVersion] = {}
    notes: list[str] = []
    for entry in value:
        version = _c7_previous_version(entry)
        if isinstance(version, str):
            notes.append(f"previousVersions: an entry is left out: {version}")
        else:
            found.setdefault(version.tag, version)
    return tuple(found.values()), tuple(notes)


def _c7_previous_version(entry: object) -> PreviousVersion | str:
    """Validate one entry; a string says why it cannot be offered (never echoes control text).

    Args:
        entry: One ``previousVersions`` entry.

    Returns:
        The version, or why it is left out.
    """
    if not isinstance(entry, dict):
        return 'it is not a {"tag": ..., "title": ...} object'
    tag, title = entry.get("tag"), entry.get("title", "")
    if not isinstance(tag, str) or not isinstance(title, str):
        return "its tag and title must be strings"
    shown = " ".join(tag.split())[:MAX_PREVIOUS_VERSION_CHARS]
    if not shown.isprintable():
        return "its tag has control or invisible characters"
    title = " ".join(title.split())
    if (
        len(tag) > MAX_PREVIOUS_VERSION_CHARS
        or branch_name(tag) is None
        or len(title) > MAX_PREVIOUS_VERSION_CHARS
        or not title.isprintable()
    ):
        return f"{shown!r} is not a tag name git accepts, or its title is too long"
    return PreviousVersion(tag=tag, title=title)
