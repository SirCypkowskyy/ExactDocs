"""Convert repository details into validated, reproducible source entries."""

import json
from typing import Any

from pydantic import ValidationError

from exactdocs.bootstrap.cli.constants import PRIVATE_NOTE
from exactdocs.bootstrap.cli.library._sources.exported import ExportedLibrary
from exactdocs.ingestion.constants import DEFAULT_MAX_SECTION_CHARS, MAX_SOURCE_REFS
from exactdocs.ingestion.dtos import SourceLibrary
from exactdocs.ingestion.errors import InvalidRepositoryUrlError
from exactdocs.ingestion.models import RepositoryUrl


def _ref_problem(url: str, ref: str) -> str | None:
    """Say why a sources file refuses the ref, if it does.

    Args:
        url: The library's repository URL.
        ref: The version's ref.

    Returns:
        The reason, as the file's model words it; ``None`` when the ref may be declared.
    """
    try:
        SourceLibrary(url=url, refs=[ref])
    except ValidationError as exc:
        reasons = [e["msg"] for e in exc.errors() if e["loc"][:1] == ("refs",)]
        return _reason(reasons[0]) if reasons else None
    return None


def count(number: int, noun: str) -> str:
    """Count a noun in English.

    Args:
        number: How many.
        noun: The noun, singular.

    Returns:
        ``1 import``, ``2 imports``.
    """
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _reason(message: str) -> str:
    """Word a validation message for a comment: without pydantic's prefix, on one line.

    Args:
        message: The message.

    Returns:
        The reason.
    """
    return " ".join(message.removeprefix("Value error, ").split())


def _manual_refs(detail: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Pick the refs to declare: the ``manual`` versions, the default one first.

    ``auto`` versions belong to the scheduled check, which adds them again from its pattern. An
    entry holds at most ``MAX_SOURCE_REFS``: the default version and the newest imported ones
    are kept.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.

    Returns:
        The refs, and a note per manual version the file cannot declare.
    """
    manual = [v for v in detail["versions"] if v.get("origin", "manual") == "manual"]
    manual.sort(key=lambda v: not v["is_default"])  # stable: the rest keep the API's ref order
    refs: list[str] = []
    notes: list[str] = []
    for version in manual:
        if (problem := _ref_problem(detail["source_url"], version["ref"])) is None:
            refs.append(version["ref"])
        else:
            notes.append(f"has the version {json.dumps(version['ref'])} left out: {problem}")
    if len(refs) > MAX_SOURCE_REFS:
        imported = {v["ref"]: v.get("imported_at") or "" for v in manual}
        default = next((v["ref"] for v in manual if v["is_default"]), None)
        pinned = [default] if default in refs else []  # the default is an auto or refused ref
        newest = sorted((r for r in refs if r not in pinned), key=imported.__getitem__)[::-1]
        kept = {*pinned, *newest[: MAX_SOURCE_REFS - len(pinned)]}
        dropped = [r for r in refs if r not in kept]
        refs = [r for r in refs if r in kept]
        notes.append(
            f"has {count(len(dropped), 'older manual version')} left out, as an entry holds "
            f"at most {MAX_SOURCE_REFS} refs: {', '.join(map(json.dumps, dropped))}"
        )
    return refs, notes


def _no_refs_note(detail: dict[str, Any], *, refused: bool) -> str:
    """Say why a library has no ref to declare.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.
        refused: Whether it has manual versions, none of which a sources file accepts.

    Returns:
        The note.
    """
    if refused:
        return "is not exported: a sources file refuses every one of its manual versions"
    if detail["versions"]:
        return (
            "is not exported: it has only auto versions, which its scheduled check imports, and "
            "an entry needs at least one manual ref"
        )
    return (
        "is not exported: it has no version yet (its first import is queued, running or failed), "
        "and an entry needs at least one ref; export again once it is imported"
    )


def _chunking(chunking: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Declare the stored chunking, unless it predates the bound a sources file checks.

    Args:
        chunking: The library's ``settings.chunking``.

    Returns:
        The chunking to declare (``None``: left out), and why it is left out.
    """
    sizes = (chunking["min_chars"], chunking["max_chars"] or 0)
    if max(sizes) > DEFAULT_MAX_SECTION_CHARS:
        note = (
            f"has its chunking left out: a size above {DEFAULT_MAX_SECTION_CHARS} characters, "
            "stored before that bound, which a sources file refuses; the library keeps it"
        )
        return None, [note]
    return {k: chunking[k] for k in ("split_level", "min_chars", "max_chars", "chunker")}, []


def _checked(entry: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Drop the settings a sources file refuses, so the entry is valid; note each one.

    Args:
        entry: The entry as read from the instance.

    Returns:
        The valid entry (``None`` when its URL, ID or refs are refused) and the notes.
    """
    notes: list[str] = []
    while True:
        try:
            SourceLibrary.model_validate(entry)
        except ValidationError as exc:
            problems: dict[str, str] = {}
            for error in exc.errors():
                problems.setdefault(str(error["loc"][0]) if error["loc"] else "", error["msg"])
            if refused := sorted(problems.keys() & {"url", "id", "refs", ""}):
                why = "; ".join(f"{name or 'entry'}: {_reason(problems[name])}" for name in refused)
                return None, [*notes, f"is not exported: a sources file refuses its {why}"]
            for name in sorted(problems):
                entry = {k: v for k, v in entry.items() if k != name}
                notes.append(f"has its {name} left out: {_reason(problems[name])}")
        else:
            return entry, notes


def _derived_id(url: str) -> str | None:
    """Return the library ID the URL gives, as when a library is added.

    Args:
        url: The repository URL.

    Returns:
        The lower-case ID, or ``None`` when the URL gives none.
    """
    try:
        return RepositoryUrl.parse(url).library_id.lower()
    except InvalidRepositoryUrlError:
        return None


def source_entry(
    detail: dict[str, Any], schedule: dict[str, Any], *, private: bool
) -> ExportedLibrary:
    """Write one library as a sources entry that plans no change against the same instance.

    Every setting a sources file manages is declared: the paths, tag rules and chunking as
    stored, the scheduled check (``false`` when off), and the title and description only when
    an owner typed them (a README's text keeps following the README). The ``id`` is declared
    only when the URL does not give it.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.
        schedule: ``GET /libraries/{owner}/{repo}/auto-sync``.
        private: Whether a credential is stored for the library (``.../access``).

    Returns:
        The entry, or ``None`` with the reason when it cannot be declared.
    """
    library = detail["id"]
    notes = [PRIVATE_NOTE] if private else []
    refs, left_out = _manual_refs(detail)
    notes += left_out
    if not refs:
        notes.append(_no_refs_note(detail, refused=bool(left_out)))
        return ExportedLibrary(library=library, entry=None, notes=tuple(notes))
    if detail.get("default_pinned") and detail.get("default_version"):
        notes.append(
            f"has its default version pinned to {json.dumps(detail['default_version'])}, which a "
            "sources file does not manage: pin it again after `exactdocs sources apply`"
        )
    url = detail["source_url"]
    entry: dict[str, Any] = {"url": url}
    if _derived_id(url) != library.lower():
        entry["id"] = library
    settings = detail["settings"]
    entry |= {
        "refs": refs,
        "include_paths": list(settings["include_paths"]),
        "exclude_paths": list(settings["exclude_paths"]),
        "tag_rules": [{"pattern": r["pattern"], "tag": r["tag"]} for r in settings["tag_rules"]],
    }
    chunking, left_out = _chunking(settings["chunking"])
    notes += left_out
    if chunking is not None:
        entry["chunking"] = chunking
    if detail.get("title_edited"):
        entry["title"] = detail["title"]
    if detail.get("description_edited"):
        entry["description"] = detail["description"]
    entry["auto_sync"] = (
        {k: schedule[k] for k in ("tag_pattern", "keep_last", "interval_minutes", "sync_branches")}
        if schedule["enabled"]
        else False
    )
    checked, left_out = _checked(entry)
    return ExportedLibrary(library=library, entry=checked, notes=(*notes, *left_out))
