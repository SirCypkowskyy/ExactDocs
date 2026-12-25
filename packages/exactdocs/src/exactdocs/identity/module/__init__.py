"""Wiring of the identity domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in.
"""

from exactdocs.identity.module._identity import IdentityModule

__all__ = ["IdentityModule"]
