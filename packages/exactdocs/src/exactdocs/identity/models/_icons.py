"""The icons a sign-in provider shows: a built-in one, or an operator's own and its image types."""

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum


class BuiltInIcon(StrEnum):
    """An icon the web UI ships for a well-known provider; named, never served by ExactDocs."""

    DISCORD = "discord"
    GITHUB = "github"
    GOOGLE = "google"
    MICROSOFT = "microsoft"


class IconMediaType(StrEnum):
    """The image types a provider's own icon may have, read from its content."""

    PNG = "image/png"
    """A PNG image."""
    WEBP = "image/webp"
    """A WebP image."""
    SVG = "image/svg+xml"
    """An SVG image, rebuilt from the allowlist."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderIcon:
    """An operator's own icon for a sign-in provider, checked and sanitised when it was read.

    ExactDocs serves it from its own origin; ``version`` changes with the content, so a URL that
    carries it may be cached.
    """

    media_type: IconMediaType
    """The image type, sent as the icon's ``Content-Type``."""
    content: bytes = field(repr=False)
    """The file's bytes (an SVG's rebuilt from the allowlist)."""

    @property
    def version(self) -> str:
        """A short digest of the content.

        Returns:
            The first 16 hex digits of its SHA-256.
        """
        return hashlib.sha256(self.content).hexdigest()[:16]
