"""Constants of the sign-in provider icons."""

from typing import Final

MAX_ICON_BYTES: Final[int] = 64 * 2**10
"""Largest icon file a sign-in provider may have; a bigger one stops the server at start."""
MAX_ICON_PIXELS: Final[int] = 512
"""Widest and highest an icon may be, in pixels (an SVG only when it states an absolute size): a
button shows it at a few dozen pixels, and a browser decodes a raster image whole."""
MAX_ICON_SVG_DEPTH: Final[int] = 32
"""How deep an SVG icon's elements may nest."""
ICON_PNG_SIGNATURE: Final[bytes] = b"\x89PNG\r\n\x1a\n"
"""What every PNG file starts with."""
_PNG_HEADER_END: Final[int] = 24
"""A PNG's width and height end here (signature, then the ``IHDR`` chunk's length and type)."""
_WEBP_VP8_END: Final[int] = 30
"""A lossy WebP's width and height (``VP8 ``) end here."""
_WEBP_VP8L_END: Final[int] = 25
"""A lossless WebP's width and height (``VP8L``) end here."""
_WEBP_VP8X_END: Final[int] = 30
"""An extended WebP's canvas size (``VP8X``) ends here."""
_VP8_START_CODE: Final[bytes] = b"\x9d\x01\x2a"
"""The start code of a lossy WebP frame, before its size."""
_VP8L_SIGNATURE: Final[int] = 0x2F
"""The first byte of a lossless WebP bitstream."""
ICON_SVG_NAMESPACE: Final[str] = "http://www.w3.org/2000/svg"
"""SVG's namespace: an SVG icon's root must be in it, and every element kept is."""
ICON_XLINK_NAMESPACE: Final[str] = "http://www.w3.org/1999/xlink"
"""Where SVG 1.1 puts ``href``; an icon keeps it as SVG 2's plain ``href``."""
ICON_ALLOWED_SVG_ELEMENTS: Final[frozenset[str]] = frozenset(
    {
        "svg", "g", "defs", "symbol", "use", "path", "rect", "circle", "ellipse", "line",
        "polyline", "polygon", "linearGradient", "radialGradient", "stop", "clipPath", "mask",
        "title", "desc",
    }
)  # fmt: skip
"""The SVG elements an icon keeps: shapes, groups, gradients, clips and masks. Anything else
(``script``, ``foreignObject``, ``style``, ``image``, ``a``, animation, text) is dropped with its
children."""
ICON_KEPT_TEXT_ELEMENTS: Final[frozenset[str]] = frozenset({"title", "desc"})
"""The only elements of an SVG icon whose text is kept."""
ICON_ALLOWED_PROPERTIES: Final[frozenset[str]] = frozenset(
    {
        "id", "class", "viewBox", "preserveAspectRatio", "version", "width", "height", "x", "y",
        "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "d", "points",
        "transform", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width",
        "stroke-opacity", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit",
        "stroke-dasharray", "stroke-dashoffset", "opacity", "clip-path", "clip-rule", "mask",
        "gradientUnits", "gradientTransform", "spreadMethod", "offset", "stop-color",
        "stop-opacity", "color", "display", "visibility", "clipPathUnits", "maskUnits",
        "maskContentUnits", "vector-effect", "shape-rendering", "paint-order",
    }
)  # fmt: skip
"""The attributes (and ``style`` properties) an SVG icon keeps: geometry and presentation only.
Event handlers (``on*``) and anything in another namespace are never among them."""
ICON_LOCAL_REFERENCE: Final[str] = r"#[A-Za-z_][\w.:-]*"
"""A reference into the SVG itself (``#id``): the only kind an icon's ``href`` and ``url()``
may hold."""
ICON_UNSAFE_VALUE: Final[str] = r"\\|javascript\s*:|vbscript\s*:|data\s*:|expression\s*\(|@"
"""What drops an SVG icon's attribute or ``style`` property: a CSS escape, a script or data URL,
an old IE expression or an at-rule."""
