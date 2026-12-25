"""``resolve_outbound``: the settings read from the environment and the overrides."""

from collections.abc import Mapping

from exactdocs_kernel.constants import CA_BUNDLE_VARIABLES
from exactdocs_kernel.network._outbound import OutboundNetwork


def resolve_outbound(
    environ: Mapping[str, str],
    *,
    http_proxy: str | None = None,
    https_proxy: str | None = None,
    no_proxy: str | None = None,
    ca_bundle: str | None = None,
) -> OutboundNetwork:
    """Resolve the outbound settings from the environment and the overrides.

    Each setting is the override when one is given, else the standard variable: ``http_proxy``
    then ``HTTP_PROXY`` (``https_proxy``/``HTTPS_PROXY`` likewise), then ``all_proxy`` /
    ``ALL_PROXY`` for either scheme; ``no_proxy`` then ``NO_PROXY``; ``SSL_CERT_FILE``, then
    ``REQUESTS_CA_BUNDLE``, then ``CURL_CA_BUNDLE``. A blank variable counts as unset. A proxy
    without a scheme is ``http://``.

    Args:
        environ: The process environment.
        http_proxy: Replaces the proxy of ``http://`` URLs.
        https_proxy: Replaces the proxy of ``https://`` URLs.
        no_proxy: Replaces ``NO_PROXY`` (an empty text: no exceptions).
        ca_bundle: Replaces the CA bundle file.

    Returns:
        The settings; building them raises ``ValueError`` for a proxy that is not a usable URL
        (the message names it without credentials).
    """
    every = _first(environ, "all_proxy", "ALL_PROXY")
    exceptions = _first(environ, "no_proxy", "NO_PROXY") if no_proxy is None else no_proxy
    return OutboundNetwork(
        http_proxy=_with_scheme(
            _blank(http_proxy) or _first(environ, "http_proxy", "HTTP_PROXY") or every
        ),
        https_proxy=_with_scheme(
            _blank(https_proxy) or _first(environ, "https_proxy", "HTTPS_PROXY") or every
        ),
        no_proxy=_entries(exceptions or ""),
        ca_bundle=_blank(ca_bundle) or _first(environ, *CA_BUNDLE_VARIABLES[:3]),
    )


def _blank(value: str | None) -> str | None:
    """Read a blank text as unset.

    Args:
        value: The text.

    Returns:
        It, stripped, or ``None`` when empty.
    """
    return (value or "").strip() or None


def _first(environ: Mapping[str, str], *names: str) -> str | None:
    """Return the first of the variables that is set and not blank.

    Args:
        environ: The environment.
        *names: The variables, strongest first.

    Returns:
        Its value, stripped, or ``None``.
    """
    return next((value for name in names if (value := _blank(environ.get(name)))), None)


def _with_scheme(proxy: str | None) -> str | None:
    """Give a proxy without a scheme ``http://``, as curl does.

    Args:
        proxy: The proxy, as configured.

    Returns:
        It, with a scheme.
    """
    if proxy is None or "://" in proxy:
        return proxy
    return f"http://{proxy}"


def _entries(text: str) -> tuple[str, ...]:
    """Split a ``NO_PROXY`` value into its entries.

    Args:
        text: Comma- or whitespace-separated entries.

    Returns:
        The entries, lower case, without blanks or repeats.
    """
    found = (entry.strip().lower() for entry in text.replace(",", " ").split())
    return tuple(dict.fromkeys(entry for entry in found if entry))
