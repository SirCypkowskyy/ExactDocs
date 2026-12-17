"""Operator-supplied icons of sign-in providers: PNG, WebP or SVG, bounded in size and sanitised.

An icon is read once, when the server starts, from the file a provider's ``icon_file`` names, and
served from ExactDocs' own origin (``GET /api/v1/auth/<name>/icon``), never from the provider's.
What is accepted:

- at most ``MAX_ICON_BYTES``, and at most ``MAX_ICON_PIXELS`` wide and high (read from the PNG
  ``IHDR`` chunk, the WebP ``VP8``/``VP8L``/``VP8X`` header, or an SVG's own ``width`` and
  ``height`` when they are absolute);
- the type is told by the content (its magic bytes), never by the file's name;
- an SVG is rebuilt from an allowlist: SVG elements that draw shapes and gradients, their
  presentation attributes, references to its own ``#ids`` only. Scripts, event handlers,
  ``foreignObject``, ``style`` elements, external references (``href``, ``url(...)``) and
  anything outside the SVG namespace are dropped; a DOCTYPE (and so any entity) is refused.
"""

from pathlib import Path

from exactdocs.identity.adapters.driven._svg import sanitised_svg
from exactdocs.identity.constants import (
    ICON_PNG_SIGNATURE,
    MAX_ICON_BYTES,
    MAX_ICON_PIXELS,
)
from exactdocs.identity.constants._icons import (
    _PNG_HEADER_END,
    _VP8_START_CODE,
    _VP8L_SIGNATURE,
    _WEBP_VP8_END,
    _WEBP_VP8L_END,
    _WEBP_VP8X_END,
)
from exactdocs.identity.models import IconMediaType, ProviderIcon


def read_icon(path: Path) -> ProviderIcon:
    """Read an icon file and check it (see the module docstring).

    Args:
        path: The file.

    Returns:
        The icon, an SVG sanitised.

    Raises:
        ValueError: It cannot be read, is too big, or is no acceptable PNG, WebP or SVG.
    """
    try:
        with path.open("rb") as file:
            content = file.read(MAX_ICON_BYTES + 1)
    except OSError as error:
        message = f"the icon file cannot be read ({error.strerror or type(error).__name__})"
        raise ValueError(message) from None
    return check_icon(content)


def check_icon(content: bytes) -> ProviderIcon:
    """Check an icon's bytes and return it, an SVG rebuilt from the allowlist.

    Args:
        content: The file's bytes.

    Returns:
        The icon.

    Raises:
        ValueError: Too big, too many pixels, or not a PNG, WebP or SVG this accepts.
    """
    if len(content) > MAX_ICON_BYTES:
        message = f"the icon is larger than {MAX_ICON_BYTES} bytes"
        raise ValueError(message)
    if content.startswith(ICON_PNG_SIGNATURE):
        media_type, (width, height) = IconMediaType.PNG, _png_size(content)
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        media_type, (width, height) = IconMediaType.WEBP, _webp_size(content)
    else:
        media_type = IconMediaType.SVG
        content, (width, height) = sanitised_svg(content)
    if width == 0 or height == 0:
        message = "the icon has no pixels"
        raise ValueError(message)
    if (width or 0) > MAX_ICON_PIXELS or (height or 0) > MAX_ICON_PIXELS:
        message = f"the icon is larger than {MAX_ICON_PIXELS}x{MAX_ICON_PIXELS} pixels"
        raise ValueError(message)
    return ProviderIcon(media_type=media_type, content=content)


def _png_size(content: bytes) -> tuple[int, int]:
    """Read a PNG's width and height from its ``IHDR`` chunk (always the first).

    Args:
        content: The PNG.

    Returns:
        Width and height.

    Raises:
        ValueError: The PNG has no ``IHDR`` chunk where one must be.
    """
    if len(content) < _PNG_HEADER_END or content[12:16] != b"IHDR":
        message = "the PNG icon is malformed"
        raise ValueError(message)
    return int.from_bytes(content[16:20], "big"), int.from_bytes(content[20:24], "big")


def _webp_size(content: bytes) -> tuple[int, int]:
    """Read a WebP's width and height from its first chunk (``VP8 ``, ``VP8L`` or ``VP8X``).

    Args:
        content: The WebP.

    Returns:
        Width and height.

    Raises:
        ValueError: The first chunk is none of the three, or too short.
    """
    chunk = content[12:16]
    if chunk == b"VP8 " and len(content) >= _WEBP_VP8_END and content[23:26] == _VP8_START_CODE:
        width = int.from_bytes(content[26:28], "little") & 0x3FFF
        height = int.from_bytes(content[28:30], "little") & 0x3FFF
        return width, height
    if chunk == b"VP8L" and len(content) >= _WEBP_VP8L_END and content[20] == _VP8L_SIGNATURE:
        bits = int.from_bytes(content[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X" and len(content) >= _WEBP_VP8X_END:
        width = int.from_bytes(content[24:27], "little") + 1
        height = int.from_bytes(content[27:30], "little") + 1
        return width, height
    message = "the WebP icon is malformed"
    raise ValueError(message)
