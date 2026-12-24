"""A library with its versions, where it is hosted, and the role an action on it needs."""

from dataclasses import dataclass, field
from enum import StrEnum

from exactdocs.catalog.constants import _SHORT_SHA, _STABLE_SEMVER
from exactdocs.catalog.errors import AmbiguousCommitError, DuplicateVersionRefError
from exactdocs.catalog.models._ids import LibraryId, VersionRef
from exactdocs.catalog.models._settings import LibrarySettings
from exactdocs.catalog.models._versions import RefKind, Version
from exactdocs_kernel import respelled


class HostKind(StrEnum):
    """Where the repository is hosted; `git` is any other HTTPS/SSH git server."""

    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"
    GITEA = "gitea"
    GIT = "git"


@dataclass(frozen=True, slots=True, kw_only=True)
class Library:
    """A documented library and its imported versions."""

    id: LibraryId
    """``/owner/repo``."""
    title: str
    """Display name."""
    source_url: str
    """Where the repository is cloned from."""
    host: HostKind
    """What kind of server hosts the repository."""
    description: str = ""
    """What the library is; from the README unless a user typed it."""
    default_branch: VersionRef | None = None
    """The repository's default branch, once known."""
    settings: LibrarySettings = field(default_factory=LibrarySettings)
    """Import settings for every version."""
    versions: frozenset[Version] = field(default_factory=frozenset)
    """The imported versions, one per ref."""
    title_edited: bool = False
    """A user typed the title: README imports never touch it again."""
    description_edited: bool = False
    """A user typed the description: README imports never touch it again."""
    pinned_version: VersionRef | None = None
    """The version an owner chose as the default (LIB-10); it wins over the rule while imported."""
    rules: tuple[str, ...] = ()
    """What the default version's ``context7.json`` tells agents (LIB-06); untrusted text."""
    logo: str | None = None
    """The ``digest`` of the library's ``LibraryLogo`` (#504); ``None`` while it has none. Only
    ``LibraryLogos`` writes it: saving a library never changes it."""

    def __post_init__(self) -> None:
        """Refuse two versions of one ref.

        Raises:
            DuplicateVersionRefError: A ref is listed twice.
        """
        refs = [v.ref for v in self.versions]
        if len(set(refs)) != len(refs):
            duplicate = next(r for r in refs if refs.count(r) > 1)
            raise DuplicateVersionRefError(duplicate.value)

    def default_version(self) -> Version | None:
        """Pick what `/owner/repo` without a ref means (docs/user-stories.md, *Default version*).

        The pinned version while it is imported (LIB-10); else the highest stable semver tag;
        else the default branch's version; else the version imported last. Ties go to the larger
        ref so the answer never depends on set order.

        Returns:
            The default version; ``None`` when nothing is imported.
        """
        if pinned := self._pinned():
            return pinned
        stable = [
            (semver, version)
            for version in self.versions
            if version.kind is RefKind.TAG and (semver := _stable_semver(version.ref.value))
        ]
        if stable:
            return max(stable, key=lambda found: (found[0], found[1].ref.value))[1]
        branch = next(
            (v for v in self.versions if v.kind is RefKind.BRANCH and v.ref == self.default_branch),
            None,
        )
        if branch:
            return branch
        if not self.versions:
            return None
        return max(self.versions, key=lambda v: (v.imported_at, v.ref.value))

    def default_is_pinned(self) -> bool:
        """Tell whether the default version is the one an owner pinned, not the rule's choice.

        Returns:
            True while the pinned version is imported.
        """
        return self._pinned() is not None

    def _pinned(self) -> Version | None:
        """Find the pinned version among the imported ones.

        Returns:
            The pinned version; ``None`` when none is pinned or it is not imported.
        """
        return next((v for v in self.versions if v.ref == self.pinned_version), None)

    def find_version(self, ref: VersionRef) -> Version | None:
        """Find the version imported from exactly this ref, else the commit a short SHA names.

        Refs are case-sensitive and the match is never fuzzy: a SHA prefix of 7 or more
        characters counts only when exactly one commit version starts with it.

        Args:
            ref: The ref asked for, or a commit SHA prefix.

        Returns:
            The version; ``None`` when no ref or commit matches.

        Raises:
            AmbiguousCommitError: The prefix matches commit versions of different commits.
        """
        exact = next((v for v in self.versions if v.ref == ref), None)
        prefix = ref.value.lower()
        if exact or not _SHORT_SHA.fullmatch(prefix):
            return exact
        matches = [
            v for v in self.versions if v.kind is RefKind.COMMIT and v.commit_sha.startswith(prefix)
        ]
        if len({v.commit_sha for v in matches}) > 1:  # refs of one commit are not ambiguous
            raise AmbiguousCommitError(prefix)
        return min(matches, key=lambda v: v.ref.value) if matches else None

    def respelled_version(self, ref: VersionRef) -> Version | None:
        """Find the one version ``ref`` names but for a leading ``v`` (#605): ``v1.2`` for ``1.2``.

        Only reader-facing lookups ask for it, after ``find_version`` found nothing; the version
        is never a nearby one (``exactdocs_kernel.respelled``).

        Args:
            ref: The ref asked for.

        Returns:
            The version; ``None`` when ``ref`` itself is imported, when no version matches, or
            when several do.
        """
        other = respelled(ref.value, (v.ref.value for v in self.versions))
        return next((v for v in self.versions if v.ref.value == other), None)

    def newest_first(self) -> list[Version]:
        """List the imported versions, the most recently imported first (ties by ref).

        Returns:
            Every version, newest first.
        """
        by_ref = sorted(self.versions, key=lambda v: v.ref.value)
        return sorted(by_ref, key=lambda v: v.imported_at, reverse=True)


def _stable_semver(tag: str) -> tuple[int, int, int] | None:
    """Read a tag as stable semver.

    Args:
        tag: The tag's name.

    Returns:
        Major, minor and patch; ``None`` for a pre-release or a tag that is not semver.
    """
    match = _STABLE_SEMVER.fullmatch(tag)
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


class Access(StrEnum):
    """The library role a caller needs for an action; the values are the role names."""

    READ = "viewer"
    """Search and read."""
    CONTRIBUTE = "contributor"
    """Import content: add versions, sync, tag articles."""
    ADMINISTER = "admin"
    """Configure the library and remove versions."""
    OWN = "creator"
    """Remove the library."""
