"""A version a library has: its ref, what kind of ref it is and the commit it serves."""

from dataclasses import dataclass

from exactdocs.ingestion.kinds import RefKind, VersionOrigin


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedRef:
    """A version a library has: its ref, what kind of ref it is and the commit it serves."""

    ref: str
    """The version's ref."""
    kind: RefKind
    """What the ref is."""
    commit_sha: str
    """The commit the version serves."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """Who asked for the version: retention only removes ``auto`` ones."""
    pinned: bool = False
    """The library's owner pinned it as the default version (LIB-10): retention keeps it."""
