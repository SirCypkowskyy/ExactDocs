"""Outbound connections: the proxy, NO_PROXY and CA bundle every client built at startup gets.

- ``outbound``: one resolution of the outbound settings (#538) and the transport that applies it.
- ``clients``: that resolution for the clients the container builds, or a ``StartupError``.

The package names no settings: ``settings`` resolves its outbound section with ``outbound``.
"""
