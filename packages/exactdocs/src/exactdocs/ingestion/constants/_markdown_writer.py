"""Constants of the Markdown the markup converters write (reStructuredText, AsciiDoc)."""

import re
from typing import Final

_SLUG_DROP: Final[re.Pattern[str]] = re.compile(r"[^\w\- ]")
"""Characters a heading anchor drops (as GitHub does, and the Markdown chunker)."""
_PARAGRAPH_START: Final[re.Pattern[str]] = re.compile(
    r"^(?:[#>+=|~-]|\d{1,9}[.)](?:\s|$)|\*(?:\s|$))"
)
"""A paragraph start Markdown would read as a heading, quote, list, rule or table: escaped."""
_INLINE_SPECIAL: Final[re.Pattern[str]] = re.compile(r"[\\`*\[\]]|<(?=[A-Za-z/!?])|&(?=#?\w+;)")
"""Characters escaped in running text so it stays text in Markdown."""
_UNDERSCORE_EDGE: Final[re.Pattern[str]] = re.compile(r"(?<![^\W_])_|_(?![^\W_])")
"""An underscore not inside a word (``_private``, ``x_``): it could open or close emphasis."""
_TRANSITION: Final[str] = "* * *"
"""A transition: never ``---``, so a body never starts with what looks like front matter."""
