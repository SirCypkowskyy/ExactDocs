"""One endpoint of a Weaviate server."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Endpoint:
    """Where a Weaviate API listens."""

    host: str
    """The host name or address."""
    port: int
    """The port."""
    secure: bool
    """Whether it speaks TLS (``https``)."""

    @property
    def url(self) -> str:
        """The endpoint as a URL, to ask the outbound settings for its proxy."""
        return f"{'https' if self.secure else 'http'}://{self.host}:{self.port}"
