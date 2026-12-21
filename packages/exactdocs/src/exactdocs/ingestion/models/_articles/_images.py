"""An image an import keeps, and how its type is told from its first bytes."""

from dataclasses import dataclass, field

from exactdocs.ingestion.constants._models import _SVG


def sniff_image(data: bytes) -> str | None:
    """Name the allowed image type by the content (never by the file name), else ``None``.

    PNG, JPEG, GIF, WebP and SVG. An SVG is a document whose root element is ``<svg``; one that
    declares entities is refused (nothing here parses it, but a browser would expand them).

    Args:
        data: The file's bytes.

    Returns:
        The media type, e.g. ``image/png``, or ``None``.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    # XML is case-sensitive: `<!entity` declares nothing, so only the exact spelling is refused.
    if _SVG.match(data[:4096]) and b"<!ENTITY" not in data:
        return "image/svg+xml"
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedImage:
    """An image an article references: its repository path, git blob SHA, sniffed type, bytes."""

    path: str
    """The image's repository path."""
    blob_sha: str
    """Its git blob SHA."""
    content_type: str
    """The media type sniffed from its bytes."""
    data: bytes = field(repr=False)
    """Its bytes."""
