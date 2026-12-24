"""Outbound network settings (#538): which proxy a connection goes through, and which CA it trusts.

One resolution for every outbound client. ``resolve_outbound`` reads the standard variables
(``HTTP_PROXY``, ``HTTPS_PROXY``, ``ALL_PROXY`` and ``NO_PROXY``, lower case winning over upper
case as in curl, ``urllib`` and ``requests``; the CA bundle from ``SSL_CERT_FILE``, then
``REQUESTS_CA_BUNDLE``, then ``CURL_CA_BUNDLE``), each of which an override replaces (bootstrap
passes ``EXACTDOCS_HTTPS_PROXY`` and the like). ``OutboundNetwork.proxy_for`` then answers, for
one URL, which proxy carries it. Clients are configured from it explicitly; a child process (git)
and the libraries that read only the environment get ``OutboundNetwork.environment()``.

``NO_PROXY`` holds comma- or space-separated entries:

- ``*`` alone: no host goes through the proxy;
- a host name matches itself and every name under it (``example.com``, ``.example.com`` and
  ``*.example.com`` all match ``example.com`` and ``docs.example.com``, as in curl);
- an IP address matches itself, a CIDR range (``10.0.0.0/8``, ``fd00::/8``) every address in it.
  A host name is never resolved to be compared: a range matches only URLs that name an address;
- any entry may end in ``:port`` (``[v6]:port`` for an IPv6 address), and then matches that port
  only.

Loopback (``localhost``, names under ``.localhost``, ``127.0.0.0/8``, ``::1``), link-local and
unspecified addresses (``169.254.0.0/16``, ``fe80::/10``: the cloud metadata endpoints) and
``metadata.google.internal`` never go through a proxy, whatever ``NO_PROXY`` says: a proxy cannot
reach this machine, and would answer for its own identity instead of ours.

Proxy URLs may carry credentials (``http://user:password@proxy:3128``). They are never shown:
``repr``, ``redact`` and ``redact_url`` replace them with ``***``.
"""

from exactdocs_kernel.network._addresses import is_public_address
from exactdocs_kernel.network._outbound import OutboundNetwork
from exactdocs_kernel.network._proxies import proxy_failure, redact_url
from exactdocs_kernel.network._resolution import resolve_outbound

__all__ = [
    "OutboundNetwork",
    "is_public_address",
    "proxy_failure",
    "redact_url",
    "resolve_outbound",
]
