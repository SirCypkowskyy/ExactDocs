"""The refs a remote advertises, and how a ref a person names is pinned to a commit."""

from dataclasses import dataclass

from exactdocs.ingestion.constants import HEADS, PEELED, TAGS
from exactdocs.ingestion.constants._models import _BAD_REF_CHARS, _MAX_BRANCH, _SHA_PREFIX
from exactdocs.ingestion.errors import AmbiguousRefError, UnknownRefError
from exactdocs.ingestion.kinds import RefKind


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoteRef:
    """One ref a remote advertises: ``refs/heads/main`` or ``refs/tags/v1.4.0`` and its object."""

    name: str
    """The full ref name, e.g. ``refs/heads/main``; ``^{}`` ends a peeled annotated tag."""
    sha: str
    """The object it points at."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoteRefs:
    """What ``git ls-remote`` saw: the branch ``HEAD`` points at (``None`` if unknown) and refs."""

    default_branch: str | None
    """The branch ``HEAD`` points at."""
    refs: tuple[RemoteRef, ...] = ()
    """Every ref listed, in git's order."""


def branch_name(raw: str) -> str | None:
    """Return ``raw`` if it is a branch name git would accept (``git check-ref-format``), else None.

    The name comes from a remote, so it is also capped and checked for control characters
    before it is stored or shown.

    Args:
        raw: A branch name without ``refs/heads/``.

    Returns:
        ``raw``, or None.
    """
    parts = raw.split("/")
    ok = (
        0 < len(raw) <= _MAX_BRANCH
        and not _BAD_REF_CHARS.search(raw)
        and all(p and not p.startswith(".") and not p.endswith(".lock") for p in parts)
        and ".." not in raw
        and "@{" not in raw
        and raw != "@"  # git refuses the single character @
        and not raw.startswith("-")
        and not raw.endswith((".", "/"))
        and raw.isprintable()
    )
    return raw if ok else None


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolvedRef:
    """A ref pinned to a commit. For a commit, ``name`` is the full SHA."""

    name: str
    """The tag or branch name, or the full commit SHA."""
    kind: RefKind
    """What the ref is."""
    commit_sha: str
    """The full SHA of the commit it names."""


def ref_tips(refs: RemoteRefs) -> tuple[ResolvedRef, ...]:
    """List the branches then the tags a remote advertises, each sorted, with commit SHAs.

    An annotated tag points at a tag object; its ``^{}`` line carries the commit, which is used.

    Args:
        refs: What the remote advertised.

    Returns:
        The branches, then the tags whose names git accepts.
    """
    branches: dict[str, str] = {}
    tags: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for ref in refs.refs:
        if ref.name.startswith(HEADS) and (name := branch_name(ref.name.removeprefix(HEADS))):
            branches[name] = ref.sha
        elif ref.name.startswith(TAGS):
            tag = ref.name.removeprefix(TAGS)
            if tag.endswith(PEELED):
                peeled[tag.removesuffix(PEELED)] = ref.sha
            else:
                tags[tag] = ref.sha
    return (
        *(
            ResolvedRef(name=n, kind=RefKind.BRANCH, commit_sha=s)
            for n, s in sorted(branches.items())
        ),
        *(
            ResolvedRef(name=n, kind=RefKind.TAG, commit_sha=peeled.get(n, s))
            for n, s in sorted(tags.items())
            if branch_name(n)
        ),
    )


def resolve_ref(refs: RemoteRefs, requested: str | None) -> ResolvedRef:
    """Pin ``requested`` to a commit using only what the remote advertises.

    No ref means the default branch. A name is a tag (preferred) or a branch; otherwise a full
    or short (7+ characters) commit SHA that is the tip of some advertised ref.
    ponytail: a commit that is not a ref tip cannot be seen by ``ls-remote``, so it is refused;
    verify it with a fetch (E3-03) if importing arbitrary commits matters.

    Args:
        refs: What the remote advertised.
        requested: A tag, a branch, a full or short commit SHA; ``None`` for the default branch.

    Returns:
        The ref, its kind and its commit.

    Raises:
        UnknownRefError: Nothing advertised matches (or there is no default branch).
        AmbiguousRefError: A short SHA starts more than one advertised commit.
    """
    tips = ref_tips(refs)
    if requested is None:
        default = next(
            (t for t in tips if t.kind is RefKind.BRANCH and t.name == refs.default_branch), None
        )
        if default is None:
            raise UnknownRefError(None)
        return default
    named = {t.kind: t for t in tips if t.name == requested}
    if found := named.get(RefKind.TAG) or named.get(RefKind.BRANCH):
        return found
    prefix = requested.lower()
    commits = {
        t.commit_sha
        for t in tips
        if _SHA_PREFIX.fullmatch(prefix) and t.commit_sha.startswith(prefix)
    }
    if len(commits) > 1:
        raise AmbiguousRefError(prefix)
    if not commits:
        raise UnknownRefError(requested)
    (sha,) = commits
    return ResolvedRef(name=sha, kind=RefKind.COMMIT, commit_sha=sha)
