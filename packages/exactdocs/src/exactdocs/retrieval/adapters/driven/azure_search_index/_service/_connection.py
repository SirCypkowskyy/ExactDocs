"""How to reach the service."""

from collections.abc import Callable
from dataclasses import dataclass, field

from azure.core.pipeline.transport import AsyncHttpTransport

from exactdocs.retrieval.adapters.driven.azure_search_index._service._credentials import Credential

type Transport = Callable[[], AsyncHttpTransport]


@dataclass(frozen=True, slots=True, kw_only=True)
class Connection:
    """How to reach the service: what both backends are built from."""

    endpoint: str
    """``https://<service>.search.windows.net``."""
    credential: Callable[[], Credential] = field(repr=False)
    """Makes the credential (a key, or an Entra ID one), at ``open``."""
    transport: Transport = field(repr=False)
    """Makes the HTTP transport, at ``open`` (tests: the in-process fake)."""
    index: str
    """The ``index`` option: the search index, and the spaces' indexes' prefix."""
    index_timeout: float
    """The ``index_timeout`` option, in seconds."""
    audience: str | None = None
    """The Entra ID audience, for a sovereign cloud; ``None``: the public cloud."""
    hidden: tuple[str, ...] = field(default=(), repr=False)
    """The secrets (the API key) no message ever repeats; never in the ``repr``."""
    proxy: str | None = field(default=None, repr=False)
    """The outbound proxy the service is reached through (#538); ``None``: directly."""
