"""Driving adapters of the catalog domain.

It holds the REST routes and MCP tools for libraries, versions and articles.

A driving adapter turns an outside request into a call on a driving port
(``catalog.ports.driving``) and the result back into a response. It holds no business rules and
never touches a driven adapter. New entry points into catalog go here.
"""
