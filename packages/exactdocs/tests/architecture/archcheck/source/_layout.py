"""One interpretation of a first-party module path."""

from dataclasses import dataclass
from typing import Self


@dataclass(frozen=True, slots=True, kw_only=True)
class Layout:
    """Location of a definition or import within the application."""

    root: str
    """Top-level package."""
    domain: str
    """Application domain or standalone package."""
    layer: str
    """Domain layer such as ports or models."""
    side: str
    """Driven or driving for a directional interface."""
    adapter: str
    """First module or package below the adapter direction."""

    @classmethod
    def parse(cls, name: str) -> Self:
        """Interpret both flat modules and package children.

        Args:
            name: Qualified module or reference.

        Returns:
            Its structural location.
        """
        root, area, layer, side, adapter, *_ = [*name.split("."), "", "", "", ""]
        domain = area if root == "exactdocs" and area and not area.startswith("_") else root
        if root != "exactdocs":
            layer, side, adapter = area, layer, side
        return cls(
            root=root,
            domain=domain,
            layer=layer,
            side=side if side in {"driving", "driven"} else "",
            adapter=adapter if layer == "adapters" else "",
        )
