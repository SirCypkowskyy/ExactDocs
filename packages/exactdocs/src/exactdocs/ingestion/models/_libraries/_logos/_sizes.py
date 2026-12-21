"""The width and height a PNG, JPEG or WebP logo declares, read from its header."""

from exactdocs.ingestion.constants._models import (
    _JPEG_FRAMES,
    _JPEG_LENGTH_FIELD,
    _JPEG_MARKER,
    _JPEG_SIZE_SEGMENT,
    _JPEG_STANDALONE,
    _JPEG_STOP,
    _PNG_HEADER,
    _PNG_SIGNATURE,
    _VP8L_SIGNATURE,
    _WEBP_HEADER,
)


def image_size(data: bytes) -> tuple[int, int] | None:
    """Read a PNG's, JPEG's or WebP's width and height from its header, without decoding it.

    Args:
        data: The file's bytes.

    Returns:
        Width and height in pixels; ``None`` for another format or a header that says none.
    """
    if data.startswith(_PNG_SIGNATURE):
        if len(data) < _PNG_HEADER or data[12:16] != b"IHDR":
            return None
        return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])
    if data.startswith(b"\xff\xd8"):
        return _jpeg_size(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp_size(data)
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Walk a JPEG's segments up to its frame header, which holds the size.

    Each step moves forward, so the walk ends within the file.

    Args:
        data: The file's bytes, starting with the start-of-image marker.

    Returns:
        Width and height; ``None`` when the file ends, or its scan starts, before a frame header.
    """
    at = 2
    while at + 4 <= len(data):
        if data[at] != _JPEG_MARKER:
            return None
        marker = data[at + 1]
        if marker == _JPEG_MARKER:  # a fill byte
            at += 1
            continue
        if marker in _JPEG_STANDALONE:
            at += 2
            continue
        length = int.from_bytes(data[at + 2 : at + 4])
        if marker in _JPEG_FRAMES:
            if length < _JPEG_SIZE_SEGMENT or at + 9 > len(data):
                return None
            return int.from_bytes(data[at + 7 : at + 9]), int.from_bytes(data[at + 5 : at + 7])
        if marker in _JPEG_STOP or length < _JPEG_LENGTH_FIELD:
            return None
        at += 2 + length
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    """Read a WebP's size from its first chunk: lossy (``VP8``), lossless or extended.

    Args:
        data: The file's bytes, a RIFF ``WEBP`` container.

    Returns:
        Width and height; ``None`` for a header that is cut short or not one of the three.
    """
    if len(data) < _WEBP_HEADER:
        return None
    chunk = data[12:16]
    if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        width, height = data[26:28], data[28:30]
        return int.from_bytes(width, "little") & 0x3FFF, int.from_bytes(height, "little") & 0x3FFF
    if chunk == b"VP8L" and data[20] == _VP8L_SIGNATURE:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":
        width, height = data[24:27], data[27:30]
        return int.from_bytes(width, "little") + 1, int.from_bytes(height, "little") + 1
    return None
