"""Driving adapters of the retrieval domain.

It holds the REST routes and MCP tools for search and documentation text.

A driving adapter turns an outside request into a call on a driving port
(``retrieval.ports.driving``) and the result back into a response. It holds no business rules and
never touches a driven adapter. New entry points into retrieval go here.
"""
