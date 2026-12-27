"""Constants of the includes DocFX documentation (Microsoft's) shares text with (#1201)."""

import re
from typing import Final

DOCFX_VERSION: Final[str] = "docfx-1"
"""Part of the key of an article with expanded includes: a new one stores those articles again."""
DOCFX_MARKER: Final[str] = "[!include"
"""What every directive starts with, in lower case; a text without it is left alone."""
DOCFX_INCLUDE: Final[re.Pattern[str]] = re.compile(
    r"\[!INCLUDE\s*\[[^\[\]\n]*\]\(\s*(?P<target>[^()\s]+)(?:\s+\"[^\"\n]*\")?\s*\)\s*\]",
    re.IGNORECASE,
)
"""``[!INCLUDE [title](path)]``, with an optional ``"title"`` after the path."""
DOCFX_ROOT: Final[str] = "~/"
"""Starts a path from the root of the documentation, read as the root of the repository."""
BLOCK_PREFIX: Final[re.Pattern[str]] = re.compile(
    r"(?P<quote>[ \t>]*)(?P<marker>(?:[-*+]|\d+[.)])[ \t]+)?"
)
"""What may stand before a directive that takes whole lines: quote marks, spaces, a list marker."""
LINK_TARGET: Final[re.Pattern[str]] = re.compile(
    r"(?P<before>\]\(|^ {0,3}\[[^\[\]\n]+\]:[ \t]*)(?P<target>[^()\s<>]+)", re.MULTILINE
)
"""The target of an inline link or image, or of a link reference definition."""
BACKTICKS: Final[re.Pattern[str]] = re.compile(r"`+")
"""A run of backticks: one that opens or closes inline code."""
BLANK_LINE: Final[re.Pattern[str]] = re.compile(r"\n[ \t>]*(?=\n)")
"""An empty line, which inline code cannot cross."""
