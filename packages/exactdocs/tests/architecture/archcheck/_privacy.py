"""Domain-private modules and symbols at the named import boundary."""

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
    if not same_domain and any(part.startswith("_") for part in owner.split(".")):
        return "private-module"
    member = target.removeprefix(owner).lstrip(".").partition(".")[0]
    if not member.startswith("_") or target == "exactdocs.__version__":
        return None
    if same_domain and (destination.is_constants or member.endswith("__")):
        return None
    return "private-symbol"
