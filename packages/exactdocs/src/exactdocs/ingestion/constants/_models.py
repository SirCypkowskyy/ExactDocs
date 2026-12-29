"""Constants of the models: limits, patterns and defaults of libraries, sources, versions, logos."""

import re
from typing import Final

from exactdocs.ingestion.constants._markup import CONVERTED_SUFFIXES
from exactdocs.ingestion.constants._restructuredtext import MARKDOWN_SUFFIXES

_ALWAYS_INVISIBLE: Final[re.Pattern[str]] = re.compile(
    # a subdivision flag (England, Scotland, Wales...) is visible text, keep it whole
    r"(?P<flag>\N{WAVING BLACK FLAG}"
    r"[\N{TAG DIGIT ZERO}-\N{TAG DIGIT NINE}"
    r"\N{TAG LATIN SMALL LETTER A}-\N{TAG LATIN SMALL LETTER Z}]"
    r"{2,7}\N{CANCEL TAG})"
    r"|[\N{ZERO WIDTH SPACE}\N{WORD JOINER}\N{ZERO WIDTH NO-BREAK SPACE}"
    r"\N{MONGOLIAN VOWEL SEPARATOR}"
    r"\N{ARABIC LETTER MARK}\N{LEFT-TO-RIGHT MARK}\N{RIGHT-TO-LEFT MARK}"
    r"\N{LEFT-TO-RIGHT EMBEDDING}-\N{RIGHT-TO-LEFT OVERRIDE}"  # embeddings, pop, overrides
    r"\N{LEFT-TO-RIGHT ISOLATE}-\N{POP DIRECTIONAL ISOLATE}"
    r"\N{FUNCTION APPLICATION}-\N{INVISIBLE PLUS}"  # invisible math operators
    r"\N{COMBINING GRAPHEME JOINER}"
    r"\N{HANGUL CHOSEONG FILLER}\N{HANGUL JUNGSEONG FILLER}\N{HANGUL FILLER}"
    r"\N{HALFWIDTH HANGUL FILLER}\N{KHMER VOWEL INHERENT AQ}\N{KHMER VOWEL INHERENT AA}"
    r"\N{BRAILLE PATTERN BLANK}"
    r"\N{VARIATION SELECTOR-17}-\N{VARIATION SELECTOR-256}"
    r"\N{LANGUAGE TAG}-\N{CANCEL TAG}"  # Unicode tag characters
    r"\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]"  # C0 and C1 controls, not \t \n \r
)
"""Characters that render as nothing (or as a control) but reach an LLM as text: zero-width space
and friends, the byte order mark, bidi controls (Trojan Source), Unicode "tag" characters and
supplementary variation selectors (byte smuggling), invisible math operators, fillers, the blank
Braille cell, and C0/C1 controls except tab, newline and carriage return (ANSI escapes, NUL).
Everything else, including every visible character and the regular variation selectors next to
emoji, is left alone. Known cost: LRM/RLM/ALM and the Mongolian vowel separator also have
typographic uses, so punctuation placement in RTL text can change. embeddings, pop, overrides
invisible math operators Unicode tag characters C0 and C1 controls, not.
"""
_JOINERS: Final[str] = r"\N{ZERO WIDTH NON-JOINER}\N{ZERO WIDTH JOINER}"
"""ZWJ and ZWNJ also carry meaning (emoji sequences, Persian and Indic scripts), so a single one
between two non-ASCII characters is kept. Next to ASCII or another joiner it can only be a hidden
channel, and it goes.
"""
_STRAY_JOINER: Final[re.Pattern[str]] = re.compile(
    rf"(?<![^\x00-\x7f{_JOINERS}])[{_JOINERS}]|[{_JOINERS}](?![^\x00-\x7f{_JOINERS}])"
)
"""Zero-width (non-)joiners left over once the invisible characters around them are removed."""
_FRONT_MATTER: Final[re.Pattern[str]] = re.compile(
    r"\A---[ \t]*\r?\n(?:(?P<yaml>.*?)\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.DOTALL
)
"""A YAML front matter block at the start of an article."""
_INLINE_PART: Final[re.Pattern[str]] = re.compile(
    r"(?:(?<=\n)[ \t]+)?(.{1,16384}(?:\n|\Z)|.{1,16384})", re.DOTALL
)
"""The parts a paragraph's text is parsed for inline markup in: whole up to 16,384 characters, a
longer one (a big table, one very long line) cut at a line end where there is one, without the next
line's indent, which markdown-it's ``newline`` rule skips. markdown-it's inline rules copy or scan
the rest of the text at each special character."""
MAX_FILE_SECONDS: Final[int] = 120
"""Processor time one file may take in one step of an import (convert, parse or chunk); over it the
file is left out and listed. On a laptop, real files of ``DEFAULT_MAX_ARTICLE_BYTES`` finish in it
in every markup: Markdown with a wide margin, reStructuredText in less than half of it."""
_MARKDOWN_INCLUDE: Final[re.Pattern[str]] = re.compile(r"\{!(?P<target>[^{}\r\n]+?)!\}")
"""A markdown-include directive and its target, without a line break or a brace, so text between
two separate braces (``{!open} or {close!}``, common in MDX) is not taken for one."""
_MAX_BASE_60: Final[int] = 10_000
"""Characters a front matter integer in base 60 (``1:30``) may have: a longer one has more digits
than Python writes as text, so JSON could not store it. The other forms have no limit here."""
_TOO_LONG_INTEGER: Final[int] = 10**4300
"""The first integer Python does not write as text (``sys.int_info.default_max_str_digits``), so
JSON cannot store it."""
_NO_ALIASES: Final[str] = "anchors and aliases are not allowed"
"""Why front matter with YAML anchors or aliases is refused (they can blow up in size)."""
MAX_TAG_RULES: Final[int] = 64
"""Tag rules a library's settings may hold."""
_MAX_RAW_TAGS: Final[int] = 100
"""Front matter tags read per article; the rest are skipped without being normalized."""
MAX_IMAGES_PER_ARTICLE: Final[int] = 100
"""Images one article may reference; the rest are not imported."""
_MAX_IMAGE_DEPTH: Final[int] = 64
"""Most path segments an image reference may have."""
_SCHEME: Final[re.Pattern[str]] = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)
"""A URL scheme (``https:``, ``data:``...): such a reference is not a repository path."""
README_TITLE_MAX: Final[int] = 120
"""Longest library title taken from a README, in characters."""
README_DESCRIPTION_MAX: Final[int] = 500
"""Longest library description taken from a README, in characters."""
_README_LABEL: Final[re.Pattern[str]] = re.compile(
    r"^\s*[\w-]+(?:\s+[\w-]+){0,2}\s*:", re.MULTILINE
)
"""A short label opening a README line (``Documentation:``): with the links after it, a nav line."""
_README_NAV_CHARS: Final[str] = " \n|-*.,;:·•"
"""What may sit between the links of a README nav line."""
_LOGO_WORDS: Final[re.Pattern[str]] = re.compile(r"\b(?:logo|banner)\b", re.IGNORECASE)
"""Words an image ``alt`` adds to the project's name (``Acme logo``)."""
_BADGE_SOURCES: Final[tuple[str, ...]] = ("badge", "shields.io", "badgen.net")
"""An image whose source holds one of these is a badge, not a logo."""
DEFAULT_GRACE_SECONDS: Final[int] = 7 * 24 * 3600
"""How long a replaced manifest is kept so that its chunk IDs can still be recognized as stale."""
_GIT_SUFFIX: Final[re.Pattern[str]] = re.compile(r"\.git\Z", re.IGNORECASE)
"""The ``.git`` a repository URL may end with."""
_HOST: Final[re.Pattern[str]] = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")
"""A host name, lower-case."""
_SSH_USER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
"""The user part of an SSH repository URL."""
_SCP_LIKE: Final[re.Pattern[str]] = re.compile(
    r"(?P<user>[A-Za-z0-9_][A-Za-z0-9._-]*)@(?P<host>[A-Za-z0-9][A-Za-z0-9.-]*):(?P<path>[^:].*)"
)
"""`user@host:path`, git's scp-like syntax. The path cannot start with `:` (`ext::...`)."""
_UNSAFE_ID_CHARS: Final[re.Pattern[str]] = re.compile(r"[^A-Za-z0-9._-]+")
"""Runs of characters a library ID cannot contain; they become ``-``."""
_ID_SEGMENTS: Final[int] = 2
"""Path segments of a library ID (``owner/repo``)."""
_LOOPBACK: Final[frozenset[str]] = frozenset({"localhost", "127.0.0.1", "::1"})
"""Host names of this machine, refused as repository hosts."""
_MAX_TOKEN: Final[int] = 4096
"""Longest access token, in characters."""
_MAX_KEY: Final[int] = 16 * 1024
"""Largest deploy key, in characters."""
_TOKEN_USER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9._-]{1,100}")
"""The user name that goes with an access token."""
_BAD_REF_CHARS: Final[re.Pattern[str]] = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]")
"""Characters git does not allow in a ref name."""
_MAX_BRANCH: Final[int] = 255
"""Longest branch name, in characters."""
_SHA_PREFIX: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{7,64}")
"""An abbreviated or full commit SHA."""
ARTICLE_SUFFIXES: Final[tuple[str, ...]] = (*MARKDOWN_SUFFIXES, *CONVERTED_SUFFIXES)
"""File suffixes of articles (Markdown, reStructuredText, AsciiDoc, DocBook): everything else in a
repository is ignored."""
_MAX_PATTERNS: Final[int] = 64
"""Path patterns a library's settings may hold."""
_MAX_PATTERN: Final[int] = 256
"""Longest path pattern, in characters."""
_MAX_PATH: Final[int] = 1024
"""Longest path a pattern is matched against, in characters."""
_MAX_SEGMENT: Final[int] = 255
"""Longest segment of such a path, in characters."""
CONTEXT7_FILE: Final[str] = "context7.json"
"""The root file context7 reads a repository's docs settings from (LIB-06)."""
CONTEXT7_MAX_BYTES: Final[int] = 64 * 2**10
"""A bigger ``context7.json`` is ignored with a warning, unread."""
INSTRUCTION_FILE_NAMES: Final[tuple[str, ...]] = ("AGENTS.md", "CLAUDE.md")
"""The instruction files kept per folder for agentic retrieval when repo guidance is on (RET-08)."""
MAX_INSTRUCTION_DIRS: Final[int] = 32
"""Folders looked in for instruction files: the root, then the selected files' folders, shallowest
first (so at most twice as many files)."""
MAX_INSTRUCTION_FILE_BYTES: Final[int] = 32 * 2**10
"""A bigger instruction file is left out with a problem (cut off while it downloads)."""
INSTRUCTIONS_NOT_READ: Final[str] = "the instruction files could not be read; the version has none"
"""The job problem when no instruction file could be read (the error's class is added)."""
MAX_CONTEXT7_RULES: Final[int] = 20
"""Rules read from a repository's ``context7.json``."""
MAX_CONTEXT7_RULE_CHARS: Final[int] = 500
"""Longest rule read from ``context7.json``, in characters."""
MAX_PREVIOUS_VERSIONS: Final[int] = 50
"""Previous versions read from ``context7.json``."""
MAX_PREVIOUS_VERSION_CHARS: Final[int] = 255
"""Longest previous-version entry of ``context7.json``, in characters."""
IMAGE_TYPES: Final[tuple[str, ...]] = (
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/svg+xml",
)
"""Media types of the images an import keeps."""
_SVG: Final[re.Pattern[bytes]] = re.compile(
    # Atomic group + tempered comment: no backtracking, so a hostile file cannot stall the loop.
    rb"\A(?:\xef\xbb\xbf)?\s*(?>(?:<\?xml[^>]*\?>|<!--(?:(?!-->).)*-->)\s*)*"
    rb"(?:<!DOCTYPE\s+svg[^>\[]*>\s*)?<svg[\s/>]",
    re.DOTALL | re.IGNORECASE,
)
"""The start of an SVG document, to tell one from other XML."""
MAX_SIMILARITY: Final[int] = 100
"""Highest rename similarity git reports, in percent."""
MAX_RENAMES: Final[int] = 10_000
"""Renames kept per version; git lists more only for a rewrite of the whole tree."""
_NUMERIC_REF: Final[re.Pattern[str]] = re.compile(r"[vV]?(\d{1,9}(?:\.\d{1,9}){0,7})")
"""A version-like ref (``v1.4.2``) and its numbers, for sorting refs."""
_ORDER_WIDTH: Final[int] = 8
"""What ``_NUMERIC_REF`` allows: ``1.4`` ranks as ``1.4.0.0.0.0.0.0``"""


# ---------------------------------------------------------------- path patterns
GLOB_CHARS: Final[frozenset[str]] = frozenset("*?{")
"""Characters that make a path pattern a glob rather than a plain path.

``[`` is not one: there are no character classes, so ``app/[locale]`` is a folder name (#234).
"""
ANY: Final[str] = "*"
"""Matches any run of characters in a path segment; as a token it is the 1-tuple ``("*",)``."""
ONE: Final[str] = "?"
"""Matches one character of a path segment; as a token it is the 1-tuple ``("?",)``."""

# ---------------------------------------------------------------- project logos (#504)
LOGO_TYPES: Final[frozenset[str]] = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/svg+xml"}
)
"""Media types a library logo may have; any other image (a GIF too) is not a logo."""
MAX_LOGO_BYTES: Final[int] = 512 * 2**10
"""Most bytes a logo file may have; a bigger one is cut off while it downloads and ignored."""
MIN_LOGO_SIDE: Final[int] = 16
"""Shortest side of a raster logo, in pixels: a smaller image is a spacer or a tracking pixel."""
MAX_LOGO_SIDE: Final[int] = 4096
"""Longest side of a raster logo, in pixels."""
MAX_LOGO_PIXELS: Final[int] = 2048 * 2048
"""Most pixels (width times height) of a raster logo: bounds what a browser decodes to show it."""
MAX_LOGO_SVG_ELEMENTS: Final[int] = 10_000
"""Most elements an SVG logo may have; a bigger drawing is not a logo."""
MAX_README_LOGOS: Final[int] = 4
"""Images the top of a README offers as logos, tried in order before the conventional files."""
_README_LOGO_TOKENS: Final[int] = 200
"""Tokens of a parsed README looked through for a logo: the logo sits at the top."""
_MAX_LOGO_SOURCE: Final[int] = 2048
"""Longest image ``src`` kept from a README as a logo; a longer one is not a logo."""
_LOGO_NAME: Final[re.Pattern[str]] = re.compile(r"(?<![a-z])logos?(?![a-z])", re.IGNORECASE)
"""Says "logo" in an image's path or ``alt`` (``logo-dark.svg``, ``acme_logo.png``, ``Acme logo``),
not inside another word (``catalogo``, ``logout``)."""
LOGO_FILES: Final[tuple[str, ...]] = (
    "logo.svg",
    "logo.png",
    ".github/logo.svg",
    ".github/logo.png",
    ".github/assets/logo.svg",
    ".github/assets/logo.png",
    "assets/logo.svg",
    "assets/logo.png",
    "assets/logo.webp",
    "assets/logo.jpg",
    "docs/public/logo.svg",
    "docs/public/logo.png",
    "docs/logo.svg",
    "docs/logo.png",
    "docs/assets/logo.svg",
    "docs/assets/logo.png",
    "docs/static/img/logo.svg",
    "website/static/img/logo.svg",
    "static/img/logo.svg",
    "public/logo.svg",
)
"""Where projects conventionally keep their logo (the root, the GitHub folder, ``assets``,
VitePress' ``docs/public``, MkDocs' ``docs/assets``, Docusaurus' ``static/img``), tried in this
order after the README's own logo images."""
_SVG_NAMESPACE: Final[str] = "http://www.w3.org/2000/svg"
"""The SVG namespace: an SVG logo's root and every element it keeps are in it."""
_XLINK_NAMESPACE: Final[str] = "http://www.w3.org/1999/xlink"
"""The XLink namespace of SVG 1.1's ``xlink:href``, written as plain ``href`` when kept."""
_XML_NAMESPACE: Final[str] = "http://www.w3.org/XML/1998/namespace"
"""The ``xml:`` namespace (``xml:space``, ``xml:lang``): its attributes are kept."""
_SVG_ELEMENTS: Final[frozenset[str]] = frozenset(
    {
        "svg", "g", "defs", "symbol", "use", "title", "desc", "style", "switch", "a",
        "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
        "text", "tspan", "textPath",
        "linearGradient", "radialGradient", "stop", "pattern", "clipPath", "mask", "marker",
        "filter", "feBlend", "feColorMatrix", "feComponentTransfer", "feComposite",
        "feConvolveMatrix", "feDiffuseLighting", "feDisplacementMap", "feDistantLight",
        "feDropShadow", "feFlood", "feFuncA", "feFuncB", "feFuncG", "feFuncR",
        "feGaussianBlur", "feMerge", "feMergeNode", "feMorphology", "feOffset",
        "fePointLight", "feSpecularLighting", "feSpotLight", "feTile", "feTurbulence",
    }
)  # fmt: skip
"""The SVG elements a logo keeps: shapes, text, paint servers, clipping, masks and filters. Any
other element is dropped with everything inside it: ``script``, ``foreignObject``, ``image`` and
``feImage`` (they run or embed other content), the animation elements (they can turn an attribute
into a ``javascript:`` link), ``metadata`` and editors' own elements."""
_UNSAFE_CSS: Final[re.Pattern[str]] = re.compile(
    r"\\|@import|expression\s*\(|javascript:|url\s*\(\s*(?![\"']?\s*#)", re.IGNORECASE
)
"""CSS or an attribute value an SVG logo does not keep: an escape (it could spell any of the rest),
an import, an IE expression, a ``javascript:`` URL, or a ``url()`` that is not a ``#fragment``
of the same document."""
_PNG_SIGNATURE: Final[bytes] = b"\x89PNG\r\n\x1a\n"
"""The first bytes of every PNG file; its ``IHDR`` chunk follows with the size."""
_PNG_HEADER: Final[int] = 24
"""Bytes of a PNG up to the end of its size: signature, ``IHDR`` length and type, width, height."""
_WEBP_HEADER: Final[int] = 30
"""Bytes of a WebP up to the end of its size, whichever of the three formats it is."""
_VP8L_SIGNATURE: Final[int] = 0x2F
"""The byte a lossless WebP bitstream (``VP8L``) starts with, before its packed size."""
_JPEG_MARKER: Final[int] = 0xFF
"""The byte every JPEG marker starts with (also the fill byte between segments)."""
_JPEG_SIZE_SEGMENT: Final[int] = 7
"""Shortest start-of-frame segment that holds the image's size (length, precision, height, width).
"""
_JPEG_LENGTH_FIELD: Final[int] = 2
"""Bytes of a JPEG segment's length field, which the length counts: a smaller length is broken."""
_JPEG_STOP: Final[frozenset[int]] = frozenset({0xD9, 0xDA})
"""JPEG end of image and start of scan: with no frame header before them, the size is unknown."""
_JPEG_FRAMES: Final[frozenset[int]] = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)
"""JPEG start-of-frame markers: the segment that holds the image's height and width."""
_JPEG_STANDALONE: Final[frozenset[int]] = frozenset(
    {0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8}
)
"""JPEG markers without a length (``TEM``, the restart markers, start of image)."""
_GITHUB_RAW_HOSTS: Final[frozenset[str]] = frozenset(
    {"raw.githubusercontent.com", "github.com", "www.github.com"}
)
"""Hosts of the absolute URLs a GitHub README gives its own images with (so that they show on
package indexes too): such a URL into the library's own repository names a file of the imported
commit, which is read from git like any other; nothing is fetched from the URL."""
