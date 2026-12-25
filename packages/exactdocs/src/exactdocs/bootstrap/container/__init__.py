"""Compose the application's adapters, domain modules and background services.

- ``_container``: ``Container``, which picks the adapters, wires the domains, and starts and stops
  everything in order.
- ``_upkeep``: its fields, and what runs in the background meanwhile.
- ``_read_only``: the container of ``serve --stdio``.
"""

from exactdocs.bootstrap.container._container import Container
from exactdocs.bootstrap.container._read_only import ReadOnlyContainer

__all__ = ["Container", "ReadOnlyContainer"]
