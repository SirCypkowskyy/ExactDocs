"""The full refs a server may be asked for instead of a bare SHA."""

from exactdocs.ingestion.models import RefKind


def full_refs(kind: RefKind, name: str) -> list[str]:
    """Name the full ref a server may be asked for instead of a bare SHA.

    Args:
        kind: What the ref is.
        name: The ref's name.

    Returns:
        ``refs/tags/<name>`` or ``refs/heads/<name>``; nothing for a commit.
    """
    prefix = {RefKind.TAG: "refs/tags/", RefKind.BRANCH: "refs/heads/"}.get(kind)
    return [] if prefix is None else [prefix + name]
