"""What an import of one version brings, what removing one leaves, and how renames chain up."""

import hashlib
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from exactdocs.ingestion.constants import INSTRUCTION_FILE_NAMES, MAX_INSTRUCTION_DIRS, MAX_RENAMES
from exactdocs.ingestion.kinds import RefKind, VersionOrigin
from exactdocs.ingestion.models._articles._images import ImportedImage
from exactdocs.ingestion.models._articles._imported import ImportedArticle
from exactdocs.ingestion.models._articles._instructions import ImportedInstruction
from exactdocs.ingestion.models._articles._renames import GitRename


def instruction_candidates(paths: Sequence[str]) -> list[str]:
    """Name the instruction files to look for: the root's and the selected files' folders'.

    Folders go shallowest first (then by name), at most ``MAX_INSTRUCTION_DIRS`` of them, each
    with every name of ``INSTRUCTION_FILE_NAMES``; a folder named ``.git`` is never one.

    Args:
        paths: The selected files, repository-relative.

    Returns:
        The repository paths, in that order.
    """
    folders = {""}
    for path in paths:
        parts = path.split("/")[:-1]
        folders.update("/".join(parts[:depth]) for depth in range(1, len(parts) + 1))
    kept = sorted(
        (f for f in folders if ".git" not in f.lower().split("/")),
        key=lambda f: (f.count("/") + bool(f), f),
    )[:MAX_INSTRUCTION_DIRS]
    return [
        f"{folder}/{name}" if folder else name for folder in kept for name in INSTRUCTION_FILE_NAMES
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedVersion:
    """Every article of one library version at one commit, chunked with ``config_hash``."""

    library: str
    """The library ID."""
    ref: str
    """The version's ref."""
    kind: RefKind
    """What the ref is."""
    commit_sha: str
    """The full SHA of the commit imported."""
    config_hash: str
    """The chunker's ``config_hash``: keys the chunk sets."""
    articles: tuple[ImportedArticle, ...]
    """Every article, chunked."""
    images: tuple[ImportedImage, ...] = ()
    """The images the articles reference, within the version's budget."""
    refresh: bool = False
    """The version must still exist when it is stored (a re-sync never re-creates a removed one)."""
    renamed_from: str | None = None
    """The ref whose commit ``renames`` were detected against, also when nothing moved (the
    version this one follows); ``None`` when no version was compared."""
    renames: tuple[GitRename, ...] = ()
    """Renames from ``renamed_from``'s commit to this one, Markdown files only."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """Given to the version when this creates it; a version that exists keeps its own."""
    instructions: tuple[ImportedInstruction, ...] = ()
    """The commit's instruction files, kept with the manifest (only with repo guidance on)."""


def git_blob_sha(data: bytes) -> str:
    """Return the SHA-1 git gives a file with exactly these bytes.

    Args:
        data: The file's bytes.

    Returns:
        The blob SHA, hexadecimal.
    """
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class Removed:
    """What the catalog took out: the manifests other domains must forget, the new default."""

    library: str
    """The library ID."""
    ref: str | None
    """The removed version; ``None`` when the whole library was removed."""
    manifest_ids: tuple[str, ...]
    """The deleted manifests."""
    default_ref: str | None
    """The library's default version now; ``None`` when none is left."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Collected:
    """What one collector deleted."""

    deleted: int
    """How many things it deleted."""


def compose_renames(
    earlier: Sequence[GitRename], latest: Sequence[GitRename], articles: Collection[str]
) -> tuple[GitRename, ...]:
    """Chain a branch's earlier renames with the ones of its latest sync.

    ``A -> B`` earlier and ``B -> C`` now gives ``A -> C`` (the lower similarity); renames of
    the latest sync stay too, unless their old path is one the earlier map already tells about.
    Entries whose target is not an article any more, or that came back to their old path, go.

    Args:
        earlier: The renames the branch had.
        latest: The renames of its latest sync.
        articles: The article paths of the new version.

    Returns:
        The chained renames, at most ``MAX_RENAMES``.
    """
    now = {r.old_path: r for r in latest}
    chained = [
        replace(
            r,
            new_path=(moved := now.get(r.new_path, r)).new_path,
            similarity=min(r.similarity, moved.similarity),
        )
        for r in earlier
    ]
    seen = {r.old_path for r in chained}
    chained += [r for r in latest if r.old_path not in seen]
    return tuple(r for r in chained if r.new_path in articles and r.new_path != r.old_path)[
        :MAX_RENAMES
    ]
