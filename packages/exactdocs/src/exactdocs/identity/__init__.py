"""Identity domain: who may use this instance (local accounts, sessions and API tokens).

It owns accounts, passwords, sessions, API tokens, sign-in through GitHub, OAuth 2, OIDC
and Cloudflare Access, and library roles. The other domains ask it, through a bridge, what
the caller may do with a library.

Public API for the composition root (``exactdocs.bootstrap``). Other domains must not import
this package; they declare their own driven port and bootstrap wires in an adapter.

Docs: [Identity](https://sircypkowskyy.github.io/ExactDocs/architecture/identity/),
[Library roles](https://sircypkowskyy.github.io/ExactDocs/architecture/identity/library-roles/).
"""

from exactdocs.identity.module import IdentityModule

__all__ = ["IdentityModule"]
