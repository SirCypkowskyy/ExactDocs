"""How a sources file is compared with the libraries the instance has: what to add or update."""

from collections.abc import Collection, Sequence
from urllib.parse import urlsplit

from exactdocs.ingestion.constants import SOURCE_MISMATCH
from exactdocs.ingestion.constants._models import _SCP_LIKE
from exactdocs.ingestion.kinds import VersionOrigin
from exactdocs.ingestion.models._libraries._records import ImportSource
from exactdocs.ingestion.models._libraries._settings import SettingsChange
from exactdocs.ingestion.models._libraries._sources_file import (
    CurrentLibrary,
    DeclaredLibrary,
    LibraryUpdate,
    SourceError,
    SourcesField,
    SourcesPlan,
)
from exactdocs.ingestion.models._sources._git._urls import RepositoryUrl
from exactdocs.ingestion.models._sources._sync._triggers import AutoSync


def _same_repository(declared: RepositoryUrl, stored: RepositoryUrl) -> bool:
    """Tell whether two URLs name one repository.

    A trailing ``/`` or ``.git`` (in any letter case) and the letter case of the scheme and
    host do not count. The path keeps its case: forges differ on whether it matters.

    Args:
        declared: The URL the file declares.
        stored: The URL the library was created from.

    Returns:
        True when they are the same repository.
    """
    return _repository_key(declared.url) == _repository_key(stored.url)


def _repository_key(url: str) -> str:
    """Spell a URL the way ``_same_repository`` compares it.

    Args:
        url: A URL that passed ``RepositoryUrl.parse``.

    Returns:
        The URL without a trailing ``/`` or ``.git``, its scheme and host in lower case.
    """
    url = url.rstrip("/")
    if url[-len(".git") :].lower() == ".git":
        url = url[: -len(".git")]
    if "://" in url:
        parts = urlsplit(url)
        user, at, host = parts.netloc.rpartition("@")
        return f"{parts.scheme.lower()}://{user}{at}{host.lower()}{parts.path}"
    if match := _SCP_LIKE.fullmatch(url):
        return f"{match['user']}@{match['host'].lower()}:{match['path']}"
    return url


def _schedule(auto_sync: AutoSync | None) -> tuple[object, ...] | None:
    """Return what a sources file can say about a schedule (not when it last ran).

    Args:
        auto_sync: A schedule, or ``None`` for off.

    Returns:
        Its settings, or ``None``.
    """
    if auto_sync is None:
        return None
    return (
        auto_sync.tag_pattern,
        auto_sync.keep_last,
        auto_sync.interval_minutes,
        auto_sync.sync_branches,
    )


def _changed_fields(declared: DeclaredLibrary, source: ImportSource) -> tuple[SourcesField, ...]:
    """List the managed settings that differ from the stored ones, compared as sets.

    Args:
        declared: The declaration.
        source: The stored settings.

    Returns:
        The fields that differ, in ``SourcesField`` order.
    """
    stored = source.selection
    pairs: tuple[tuple[SourcesField, object, object], ...] = (
        (SourcesField.INCLUDE_PATHS, declared.include, frozenset(stored.include)),
        (SourcesField.EXCLUDE_PATHS, declared.exclude, frozenset(stored.exclude)),
        (SourcesField.TAG_RULES, declared.tag_rules, frozenset(source.tag_rules)),
    )
    changed = [
        name for name, wanted, have in pairs if wanted is not None and frozenset(wanted) != have
    ]
    if declared.chunking is not None and declared.chunking != source.chunking:
        changed.append(SourcesField.CHUNKING)
    if declared.title is not None and declared.title != source.title:
        changed.append(SourcesField.TITLE)
    if declared.description is not None and declared.description != source.description:
        changed.append(SourcesField.DESCRIPTION)
    return tuple(changed)


def _reprocess_of(changed: Collection[SourcesField]) -> SettingsChange | None:
    """Say which re-processing a settings change queues (as ``UpdateLibrarySettings`` does).

    Args:
        changed: The settings that change.

    Returns:
        The widest change, or ``None``.
    """
    if {SourcesField.INCLUDE_PATHS, SourcesField.EXCLUDE_PATHS} & set(changed):
        return SettingsChange.PATHS
    if SourcesField.CHUNKING in changed:
        return SettingsChange.CHUNKING
    if SourcesField.TAG_RULES in changed:
        return SettingsChange.TAGS
    return None


def _update_of(declared: DeclaredLibrary, current: CurrentLibrary, *, prune: bool) -> LibraryUpdate:
    """Compare one declared library with what the instance has.

    Args:
        declared: The declaration.
        current: The library as it is.
        prune: Whether undeclared versions are removed.

    Returns:
        The difference (``writes`` false and no undeclared version: unchanged).
    """
    present = {v.ref for v in current.versions} | current.busy_refs
    changed = _changed_fields(declared, current.source)
    reprocess = _reprocess_of(changed)
    if not (current.versions or current.busy_refs):
        reprocess = None  # nothing to re-process: imports to come read the new settings
    wanted = set(declared.refs)
    return LibraryUpdate(
        declared=declared,
        current=current,
        changed=changed,
        refs_to_add=tuple(r for r in declared.refs if r not in present),
        auto_sync_changes=declared.manages_auto_sync
        and _schedule(declared.auto_sync) != _schedule(current.auto_sync),
        reprocess=reprocess,
        undeclared_versions=tuple(
            v.ref
            for v in current.versions
            if v.origin is VersionOrigin.MANUAL and v.ref not in wanted
        ),
        prune=prune,
    )


def plan_sources(
    declared: Sequence[DeclaredLibrary], current: Sequence[CurrentLibrary], *, prune: bool = False
) -> SourcesPlan:
    """Compare a sources file with the instance (pure; nothing is called).

    A declared library that does not exist is created; one that exists with the same repository
    is compared setting by setting, only for the settings it manages; one whose ID exists with
    another repository is a ``source_mismatch`` error. A declared ref is present when it is a
    version or its import is queued or running, so an apply right after another one is a no-op.
    ``manual`` versions the file does not declare and libraries it does not declare are always
    listed, and removed by apply only with ``prune``; ``auto`` versions are never listed.

    Args:
        declared: The libraries the file declares, IDs unique.
        current: Every library of the instance.
        prune: Whether apply removes what the file does not declare.

    Returns:
        The plan.
    """
    have = {c.library_id: c for c in current}
    create: list[DeclaredLibrary] = []
    update: list[LibraryUpdate] = []
    unchanged: list[str] = []
    errors: list[SourceError] = []
    for wanted in declared:
        found = have.get(wanted.library_id)
        if found is None:
            create.append(wanted)
        elif not _same_repository(wanted.url, found.source.url):
            message = (
                f"library {wanted.library_id!r} exists with another repository URL; "
                "declare that URL or another id"
            )
            errors.append(
                SourceError(library_id=wanted.library_id, code=SOURCE_MISMATCH, message=message)
            )
        elif (diff := _update_of(wanted, found, prune=prune)).writes or diff.undeclared_versions:
            update.append(diff)
        else:
            unchanged.append(found.library_id)
    named = {d.library_id for d in declared}
    return SourcesPlan(
        create=tuple(create),
        update=tuple(update),
        unchanged=tuple(unchanged),
        undeclared=tuple(c for c in current if c.library_id not in named),
        errors=tuple(errors),
        prune=prune,
    )
