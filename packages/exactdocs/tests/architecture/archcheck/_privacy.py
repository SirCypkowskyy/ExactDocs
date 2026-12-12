"""Domain-private modules and explicit package boundaries."""

from archcheck._index import Index
from archcheck.module import Module


def privacy(source: Module, target: str, index: Index) -> str | None:
    """Check the named import, allowing private implementation behind a public export.

    Args:
        source: Importing module.
        target: Path before following re-exports.
        index: Workspace bindings.

    Returns:
        A privacy violation, if any.
    """
    owner = index.owner(target)
    if not owner or owner == source.name:
        return None
    destination = index.files[owner]
    same_domain = source.domain == destination.domain
    if not same_domain and any(
        p.startswith("_") and not p.endswith("__") for p in owner.split(".")
    ):
        return "private-module"
    member = target.removeprefix(owner).lstrip(".").partition(".")[0]
    private = member.startswith("_") and not member.endswith("__")
    if private and not (same_domain and destination.is_constants):
        return "private-symbol"
    if (
        same_domain
        or destination.layout.root not in {"exactdocs", "exactdocs_kernel"}
        or destination.domain in {"bootstrap", "exactdocs"}
    ):
        return None
    if destination.path.stem != "__init__" or (member and member not in index.exports[owner]):
        return "non-public-import"
    return None
