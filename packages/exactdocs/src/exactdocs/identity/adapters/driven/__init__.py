"""Driven adapters of the identity domain.

It holds the SQL and in-memory stores, password hashing and the sign-in providers
(GitHub, OAuth 2, OIDC, Cloudflare Access).

A driven adapter implements a driven port (``identity.ports.driven``) on top of a real
technology. The domain calls it and never imports it; ``exactdocs.bootstrap`` chooses which
adapter to wire. A new store, client or backend for identity goes here.
"""
