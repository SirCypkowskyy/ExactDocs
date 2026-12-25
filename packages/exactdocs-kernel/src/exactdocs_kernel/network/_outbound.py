"""``OutboundNetwork``: the resolved outbound settings."""

import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

from exactdocs_kernel.constants import (
    _DEFAULT_PORTS,
    _PUBLISHED_DIRECT,
    _SCHEME_PROXY,
    CA_BUNDLE_VARIABLES,
    REDACTED,
)
from exactdocs_kernel.network._addresses import always_direct
from exactdocs_kernel.network._no_proxy import entry_matches, published_entry
from exactdocs_kernel.network._proxies import proxy_secrets, redact_url, usable_proxy


@dataclass(frozen=True, slots=True, kw_only=True)
class OutboundNetwork:
    """The resolved outbound settings: the proxy of each scheme, the exceptions, the CA bundle.

    The default (no proxy, no exceptions, no CA bundle) connects directly and trusts the system's
    certificates: what every client did before a proxy was configured.
    """

    http_proxy: str | None = None
    """The proxy of ``http://`` URLs, credentials included; ``None``: direct."""
    https_proxy: str | None = None
    """The proxy of ``https://`` URLs (``CONNECT``), credentials included; ``None``: direct."""
    no_proxy: tuple[str, ...] = ()
    """The ``NO_PROXY`` entries, lower case: the hosts, domains, addresses and ranges reached
    directly."""
    ca_bundle: str | None = None
    """A PEM file of the certificates TLS connections trust instead of the system's (a company CA
    that a proxy re-signs with); ``None``: the system's."""

    def __post_init__(self) -> None:
        """Refuse a proxy that is not a URL a client can use.

        Raises:
            ValueError: A proxy is not ``http(s)://`` or ``socks5://`` with a host, or its port
                is invalid. The message never repeats its credentials.
        """
        for name, value in (("http_proxy", self.http_proxy), ("https_proxy", self.https_proxy)):
            if value is not None and not usable_proxy(value):
                message = (
                    f"{name} {redact_url(value)!r} is not a proxy URL: use "
                    "http://host:port (or https://, socks5://), credentials as user:password@"
                )
                raise ValueError(message)

    def __repr__(self) -> str:
        """Show the settings with the proxies' credentials replaced.

        Returns:
            The representation.
        """
        shown = ", ".join(
            f"{name}={value!r}"
            for name, value in (
                ("http_proxy", None if self.http_proxy is None else redact_url(self.http_proxy)),
                ("https_proxy", None if self.https_proxy is None else redact_url(self.https_proxy)),
                ("no_proxy", self.no_proxy),
                ("ca_bundle", self.ca_bundle),
            )
        )
        return f"OutboundNetwork({shown})"

    @property
    def proxied(self) -> bool:
        """Whether any scheme goes through a proxy."""
        return self.http_proxy is not None or self.https_proxy is not None

    def proxy_for(self, url: str) -> str | None:
        """Return the proxy a request to this URL goes through.

        Args:
            url: The URL to reach.

        Returns:
            The proxy URL (with its credentials), or ``None`` to connect directly: no proxy for
            the scheme (only ``http``/``ws`` and ``https``/``wss`` use one), a host ``NO_PROXY``
            lists, loopback, link-local, or a URL that cannot be read.
        """
        try:
            parts = urlsplit(url.strip())
            port = parts.port
        except ValueError:
            return None
        scheme = parts.scheme.lower()
        match _SCHEME_PROXY.get(scheme):
            case "http":
                proxy = self.http_proxy
            case "https":
                proxy = self.https_proxy
            case _:
                proxy = None
        if proxy is None or self.bypasses(parts.hostname or "", port or _DEFAULT_PORTS[scheme]):
            return None
        return proxy

    def bypasses(self, host: str, port: int | None = None) -> bool:
        """Whether a host is reached directly, whatever the scheme.

        Args:
            host: A host name or IP address (brackets around an IPv6 address are fine).
            port: The port connected to, for ``NO_PROXY`` entries that name one.

        Returns:
            True for an empty host, loopback, link-local, the metadata server, and every host a
            ``NO_PROXY`` entry matches.
        """
        name = host.strip().removeprefix("[").removesuffix("]").rstrip(".").lower()
        if not name or always_direct(name):
            return True
        return any(entry_matches(entry, name, port) for entry in self.no_proxy)

    def tls_context(self) -> ssl.SSLContext | None:
        """A TLS context that trusts exactly the CA bundle's certificates.

        Returns:
            The context (verification on, host names checked), or ``None`` when no bundle is
            configured: the client keeps its own default trust. Verification is never off.
        """
        if self.ca_bundle is None:
            return None
        return ssl.create_default_context(cafile=self.ca_bundle)

    def via(self, url: str) -> str:
        """Say how a URL is reached, for a log line or an error.

        Args:
            url: The URL.

        Returns:
            ``through the proxy <url without credentials>`` or ``directly``.
        """
        proxy = self.proxy_for(url)
        return "directly" if proxy is None else f"through the proxy {redact_url(proxy)}"

    def environment(self) -> dict[str, str]:
        """The standard variables that say the same, for a child process or an env-only library.

        Both spellings of each proxy variable are set (curl reads only ``http_proxy`` in lower
        case). ``NO_PROXY`` gets loopback and link-local added, domains without a leading
        ``*.``/``.`` (every client reads a bare domain as itself and the names under it).

        Returns:
            The variables: none at all for the default settings.
        """
        found: dict[str, str] = {}
        for variable, value in (("http_proxy", self.http_proxy), ("https_proxy", self.https_proxy)):
            if value is not None:
                found[variable] = found[variable.upper()] = value
        if found:
            entries = [published_entry(entry) for entry in self.no_proxy]
            direct = ",".join(dict.fromkeys([*entries, *_PUBLISHED_DIRECT]))
            found["no_proxy"] = found["NO_PROXY"] = direct
        if self.ca_bundle is not None:
            found.update(dict.fromkeys(CA_BUNDLE_VARIABLES, self.ca_bundle))
        return found

    def redact(self, text: str) -> str:
        """Remove the proxies' credentials from a text, wherever they appear in it.

        Args:
            text: A message (a library's error, a child process's output).

        Returns:
            The text with every URL's credentials, and the proxies' passwords on their own,
            replaced with ``***``.
        """
        for proxy in (self.http_proxy, self.https_proxy):
            for secret in proxy_secrets(proxy):
                text = text.replace(secret, REDACTED)
        return redact_url(text)
