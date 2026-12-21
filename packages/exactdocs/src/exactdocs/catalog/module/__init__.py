"""Wiring of the catalog domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in.
``CatalogModule.build`` hands the construction to sub-builders, one per topic of driving ports,
each with a named result, as retrieval's build does (docs/decisions/retrieval-sub-builders.md).
``_stand_ins`` holds what the build uses for the optional adapters it is not given.
"""

from exactdocs.catalog.module._catalog import CatalogModule

__all__ = ["CatalogModule"]
