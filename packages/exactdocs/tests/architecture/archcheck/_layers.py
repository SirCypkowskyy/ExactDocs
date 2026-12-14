"""Static layer direction, framework and peer restrictions."""

import sys
from fnmatch import fnmatchcase

from archcheck._layout import Layout
from archcheck.constants import FRAMEWORKS, LAYERS, PYDANTIC_LAYERS
from archcheck.module import Module
from archcheck.rules import Rule


def forbidden(source: Module, target: str) -> str | None:
    """Check external packages against the same patterns ArchUnit uses.

    Args:
        source: Importing module.
        target: Import or its origin.

    Returns:
        Broken boundary, if any.
    """
    other = Layout.parse(target)
    if other.root in sys.stdlib_module_names or other.root == "__future__":
        return None
    if source.layout.root == "exactdocs_kernel" and other.root != "exactdocs_kernel":
        return Rule.EXTERNAL_KERNEL
    if source.layout.root != "exactdocs" or source.domain in {"bootstrap", "exactdocs"}:
        return None
    if other.root == "exactdocs":
        return _internal(source, other)
    blocked = source.layer in LAYERS and any(fnmatchcase(target, pattern) for pattern in FRAMEWORKS)
    if blocked or (source.layer in PYDANTIC_LAYERS and target.startswith("pydantic")):
        return Rule.EXTERNAL_CORE
    return None


def _internal(source: Module, target: Layout) -> str | None:
    """Check the domain, its layers, then the adapter direction and ownership.

    Args:
        source: Importing module.
        target: Referenced location.

    Returns:
        Broken internal boundary or None.
    """
    if source.domain != target.domain:
        return Rule.DOMAIN_IMPORT
    layer, other = source.layer, target.layer
    # Capability ports without an explicit side get the stricter driven contract.
    driven_to_transport = (
        layer == "ports"
        and source.name != f"exactdocs.{source.domain}.ports"
        and source.side != "driving"
        and (other == "dtos" or (other == "ports" and target.side == "driving"))
    )
    if layer in LAYERS and (
        driven_to_transport
        or other == "adapters"
        or (other in LAYERS and LAYERS.index(other) > LAYERS.index(layer))
    ):
        return Rule.OUTWARD_IMPORT
    if layer == "adapters":
        if other in {"module", "use_cases"}:
            return Rule.OUTWARD_IMPORT
        if other == "adapters":
            if source.side and target.side and source.side != target.side:
                return Rule.ADAPTER_SIDE
            if (
                target.adapter
                and source.layout.adapter != target.adapter
                and not target.adapter.startswith("_")
            ):
                return Rule.ADAPTER_PEER
    return None
