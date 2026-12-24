"""How the HTTP application puts the domains' routers together.

Private to bootstrap: ``http`` is the only caller of each function here.

- ``identity``: the routes of sign-in, accounts, tokens and sharing, and who may call them.
- ``ingestion``: the routes of adding, syncing and removing libraries, their jobs and webhooks.
- ``retrieval``: the routes of retrieval modes and of the instance's AI settings.
"""
