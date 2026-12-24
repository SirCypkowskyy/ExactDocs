"""External sign-in wiring: identity providers from the settings, and the revalidation loop.

Each ``[auth.providers.<name>]`` becomes the identity domain's ``SignInPolicy`` (who is admitted,
with which role and groups, for how long) and its OIDC, OAuth2 or GitHub protocol adapter.
The redirect URI comes from ``EXACTDOCS_PUBLIC_URL``. Secrets are read at every use,
so a rotated ``client_secret_file`` needs no restart.

- ``_providers``: the providers, their policies and their HTTP client.
- ``_settings``: a provider's rules, icon and client secret, read from the settings.
- ``_revalidation``: the revalidation loop.
"""

from exactdocs.bootstrap.access.sign_in._providers import (
    SignInStandIns,
    cloudflare_access,
    sign_in_client,
    sign_in_providers,
)
from exactdocs.bootstrap.access.sign_in._revalidation import revalidating
from exactdocs.bootstrap.access.sign_in._settings import client_secret_reader

__all__ = [
    "SignInStandIns",
    "client_secret_reader",
    "cloudflare_access",
    "revalidating",
    "sign_in_client",
    "sign_in_providers",
]
