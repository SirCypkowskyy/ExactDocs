"""What a repository's root ``context7.json`` declares."""

from dataclasses import dataclass

from exactdocs.ingestion.models._sources._selection import PathSelection


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviousVersion:
    """An older tag a ``context7.json`` offers for import, with its optional display title."""

    tag: str
    """The tag, as the file gives it."""
    title: str = ""
    """Its display title, flattened to one line; empty when the file gives none."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Context7Config:
    """What a repository's ``context7.json`` says, validated and ready to apply.

    ``selection`` is ``folders`` / ``excludeFolders`` / ``excludeFiles`` as ``PathSelection``
    patterns (see ``context7_selection``), or ``None`` when the file names none of them. All
    text is untrusted repository text: title and description are flattened and cut like a
    README's, every rule is one printable line.
    """

    project_title: str | None = None
    """Its ``projectTitle``, cut like a README's title."""
    description: str | None = None
    """Its ``description``, cut like a README's description."""
    folders: tuple[str, ...] = ()
    """Its ``folders``, as given."""
    exclude_folders: tuple[str, ...] = ()
    """Its ``excludeFolders``, as given."""
    exclude_files: tuple[str, ...] = ()
    """Its ``excludeFiles``, as given."""
    rules: tuple[str, ...] = ()
    """Its ``rules``, distinct, each one line."""
    previous_versions: tuple[PreviousVersion, ...] = ()
    """Its importable ``previousVersions``, one per tag."""
    selection: PathSelection | None = None
    """The folders and excludes as patterns; ``None`` when the file names none."""
    notes: tuple[str, ...] = ()
    """What was left out of an otherwise usable file (``previousVersions`` entries), and why."""
