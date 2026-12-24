"""How the HTTP application puts the domains' routers together.

Private to bootstrap: ``http`` is the only caller of each function here.

- ``identity``: the routes of sign-in, accounts, tokens and sharing, and who may call them.
"""
