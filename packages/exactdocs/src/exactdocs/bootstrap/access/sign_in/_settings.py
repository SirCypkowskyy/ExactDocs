"""A provider's settings as the identity domain takes them: rules, icon and client secret."""

import logging
from collections.abc import Callable
from pathlib import Path

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import SignInProviderSettings
from exactdocs.identity.adapters.driven.icons import read_icon
from exactdocs.identity.errors import InvalidRoleRuleError
from exactdocs.identity.models import ProviderIcon, RoleRule, RuleGrant, RuleSource

logger = logging.getLogger(__name__)


def configured_rules(name: str, config: SignInProviderSettings) -> tuple[RoleRule, ...]:
    """Turn a provider's ``[[rules]]`` into the domain's read-only role rules.

    Args:
        name: The provider's name.
        config: Its settings.

    Returns:
        The rules, in the file's order.

    Raises:
        StartupError: A rule cannot match anyone (a malformed name or library ID).
    """
    found: list[RoleRule] = []
    for number, rule in enumerate(config.rules, start=1):
        kind, value = rule.source
        try:
            found.append(
                RoleRule(
                    id=f"config:{name}:{number}",
                    provider=name,
                    source=RuleSource(kind),
                    value=value,
                    grant=RuleGrant(rule.grant),
                    libraries=None
                    if rule.libraries is None
                    else frozenset(library.casefold() for library in rule.libraries),
                    configured=True,
                )
            )
        except InvalidRoleRuleError as error:
            message = f"sign-in provider {name!r}, rule {number}: {error}"
            raise StartupError(message) from None
    return tuple(found)


def provider_icon(name: str, path: Path) -> ProviderIcon:
    """Read and check a provider's own icon file.

    Args:
        name: The provider's name, for the message.
        path: The ``icon_file`` setting.

    Returns:
        The icon, an SVG sanitised.

    Raises:
        StartupError: The file cannot be read, or it is not an acceptable icon.
    """
    try:
        return read_icon(path)
    except ValueError as error:
        message = f"sign-in provider {name!r}: icon_file {str(path)!r}: {error}"
        raise StartupError(message) from None


def client_secret_reader(name: str, config: SignInProviderSettings) -> Callable[[], str | None]:
    """Return what reads a provider's client secret at each use.

    Args:
        name: The provider's name, for the log.
        config: The provider's settings.

    Returns:
        A function giving the secret, or ``None`` for a public client (or an unreadable file,
        which the provider then refuses as an unknown client).
    """
    secret, path = config.client_secret, config.client_secret_file
    if secret is not None:
        return secret.get_secret_value
    if path is None:
        return lambda: None

    def read() -> str | None:
        """Read the secret file.

        Returns:
            Its content without surrounding whitespace, or ``None`` when it cannot be read.
        """
        try:
            return path.read_text("utf-8").strip() or None
        except OSError as error:
            logger.warning("sign-in provider %s: client_secret_file unreadable (%s)", name, error)
            return None

    return read
