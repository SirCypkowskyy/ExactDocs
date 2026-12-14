"""Driving adapters of the usage domain: the REST routes for usage counts and the leaderboard.

A driving adapter turns an outside request into a call on a driving port
(``usage.ports.driving``) and the result back into a response. It holds no business rules and
never touches a driven adapter. New entry points into usage go here.
"""
