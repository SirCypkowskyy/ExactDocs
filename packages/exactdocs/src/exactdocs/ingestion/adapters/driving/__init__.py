"""Driving adapters of the ingestion domain: the DBOS job worker, the REST routes and MCP tools.

A driving adapter turns an outside request or a queued job into a call on a driving port
(``ingestion.ports.driving``) and the result back into a response. It holds no business rules
and never touches a driven adapter. New entry points into ingestion go here.
"""
