"""The ``[auth]`` section: sign-in providers, their role rules and Cloudflare Access.

``SignInProviderSettings`` extends ``SignInProviderFields`` with its defaults and checks;
``_section`` holds ``AuthSettings``, which gathers the rest.
"""

from exactdocs.bootstrap.settings._auth._cloudflare import CloudflareAccessSettings
from exactdocs.bootstrap.settings._auth._role_rules import RoleRuleSettings
from exactdocs.bootstrap.settings._auth._section import AuthSettings, LibraryCreationSettings
from exactdocs.bootstrap.settings._auth._sign_in import SignInProviderSettings

__all__ = [
    "AuthSettings",
    "CloudflareAccessSettings",
    "LibraryCreationSettings",
    "RoleRuleSettings",
    "SignInProviderSettings",
]
