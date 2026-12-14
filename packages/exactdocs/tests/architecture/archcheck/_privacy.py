"""Domain-private modules and symbols at the named import boundary."""

from archcheck._index import Index
from archcheck._syntax import is_private
from archcheck.module import Module
from archcheck.rules import Rule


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
    if not same_domain and any(is_private(part) for part in owner.split(".")):
        return Rule.PRIVATE_MODULE
    member = target.removeprefix(owner).lstrip(".").partition(".")[0]
    if not is_private(member):
        return None
    if same_domain and destination.is_constants:
        return None
    return Rule.PRIVATE_SYMBOL
