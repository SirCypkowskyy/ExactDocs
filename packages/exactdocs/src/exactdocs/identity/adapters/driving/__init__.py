"""Driving adapters of the identity domain.

It holds the REST routes for sign-in, accounts, tokens and roles, and the token verifiers that
authenticate ``/mcp``.

A driving adapter turns an outside request into a call on a driving port
(``identity.ports.driving``) and the result back into a response. It holds no business rules and
never touches a driven adapter. New entry points into identity go here.
"""
