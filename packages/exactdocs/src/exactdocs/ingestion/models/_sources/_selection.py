"""Which files of a repository a library imports: its include and exclude globs."""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Self

from exactdocs.ingestion.constants._models import (
    _MAX_PATH,
    _MAX_PATTERN,
    _MAX_PATTERNS,
    _MAX_SEGMENT,
    ANY,
    ARTICLE_SUFFIXES,
    GLOB_CHARS,
    ONE,
)
from exactdocs.ingestion.constants._restructuredtext import EXPLICIT_SUFFIXES
from exactdocs.ingestion.errors import (
    InvalidPathPatternError,
    PatternProblem,
)

type _Token = str | tuple[str, ...]  # text, or the alternatives of a `{a,b}`
type _Segment = tuple[_Token, ...] | None  # None: `**`, any number of folders


@dataclass(frozen=True, slots=True, kw_only=True)
class _Glob:
    """A parsed path pattern."""

    segments: tuple[_Segment, ...]
    """One per folder level; ``None`` for ``**``."""
    folder: bool
    """A plain name also selects everything below it."""


def _segment(text: str) -> _Segment:
    """Split one path segment into tokens; ``**`` alone is a globstar.

    Args:
        text: One segment of a pattern.

    Returns:
        Its tokens, or ``None`` for ``**``.

    Raises:
        InvalidPathPatternError: A ``{`` has no ``}``.
    """
    if text == "**":
        return None
    tokens: list[_Token] = []
    literal = ""
    i = 0
    while i < len(text):
        char = text[i]
        if char in GLOB_CHARS:
            if literal:
                tokens.append(literal)
                literal = ""
            if char == "{":
                end = text.find("}", i)
                if end < 0:
                    raise InvalidPathPatternError(PatternProblem.BRACE)
                tokens.append(("{", *text[i + 1 : end].split(",")))
                i = end
            elif not (char == "*" and tokens and tokens[-1] == (ANY,)):  # `**` in a name is `*`
                tokens.append((char,))
        else:
            literal += char
        i += 1
    if literal:
        tokens.append(literal)
    return tuple(tokens)


@lru_cache(maxsize=512)
def _glob(pattern: str) -> _Glob:
    """Parse a cleaned pattern. Matching never backtracks: see ``_matches``.

    Args:
        pattern: A pattern ``_clean_pattern`` accepted.

    Returns:
        The parsed pattern.
    """
    folder = not GLOB_CHARS & set(pattern)
    parts = pattern.split("/")
    if not parts[-1]:  # `docs/` is `docs/**`
        parts[-1] = "**"
    segments: list[_Segment] = []
    for part in parts:
        segment = _segment(part)
        if segment is None and segments and segments[-1] is None:
            continue  # `**/**` is `**`
        segments.append(segment)
    return _Glob(segments=tuple(segments), folder=folder)


def _name_matches(tokens: tuple[_Token, ...], name: str) -> bool:
    """Match one segment: the set of reachable positions, so the time is tokens x length.

    Args:
        tokens: A pattern segment's tokens.
        name: One name of a path.

    Returns:
        True when the whole name matches.
    """
    if len(name) > _MAX_SEGMENT:
        return False
    reach = {0}
    for token in tokens:
        if isinstance(token, str):
            reach = {p + len(token) for p in reach if name.startswith(token, p)}
        elif token == (ANY,):
            reach = set(range(min(reach), len(name) + 1)) if reach else set()
        elif token == (ONE,):
            reach = {p + 1 for p in reach if p < len(name)}
        else:
            reach = {p + len(a) for p in reach for a in token[1:] if name.startswith(a, p)}
        if not reach:
            return False
    return len(name) in reach


def _matches(glob: _Glob, path: str) -> bool:
    """Match ``path`` folder by folder, keeping the set of positions reached so far.

    ``**`` reaches every position from the first one on. Linear in pattern segments times path
    segments, whatever the pattern (a regex would backtrack on stacked wildcards).

    Args:
        glob: The parsed pattern.
        path: A repository path.

    Returns:
        True when the pattern selects the path.
    """
    if len(path) > _MAX_PATH:
        return False
    names = path.split("/")
    reach = {0}
    for segment in glob.segments:
        if segment is None:
            reach = set(range(min(reach), len(names) + 1))
        else:
            reach = {i + 1 for i in reach if i < len(names) and _name_matches(segment, names[i])}
        if not reach:
            return False
    return len(names) in reach or (glob.folder and bool(reach))


def _clean_pattern(raw: str) -> str:
    """Trim a pattern and refuse what cannot be one.

    Args:
        raw: A pattern as given.

    Returns:
        The pattern without surrounding blanks or a leading ``./``.

    Raises:
        InvalidPathPatternError: It is empty, too long, absolute, has ``.``/``..`` parts, a
            backslash or a control character.
    """
    pattern = raw.strip().removeprefix("./")
    if not pattern or len(pattern) > _MAX_PATTERN or not pattern.isprintable():
        raise InvalidPathPatternError(PatternProblem.EMPTY)
    parts = pattern.split("/")
    if (
        pattern.startswith("/")
        or "\\" in pattern
        or any(p in {"", ".", ".."} for p in parts[:-1])
        or parts[-1] in {".", ".."}
    ):
        raise InvalidPathPatternError(PatternProblem.PATH)
    _glob(pattern)  # fails on an unclosed brace
    return pattern


@dataclass(frozen=True, slots=True, kw_only=True)
class PathSelection:
    """Which repository files are articles: ``include`` minus ``exclude``, only articles' suffixes.

    Articles are ``.md``/``.mdx`` (Markdown), ``.rst`` (reStructuredText),
    ``.adoc``/``.asciidoc`` (AsciiDoc) and ``.sgml`` (DocBook XML) files, and ``.txt`` files (read
    as reStructuredText, #435) and ``.xml`` files (read as DocBook, #753) that an include pattern
    naming their suffix selects.
    Patterns are repo-relative with ``/`` (an absolute path, ``..`` or a backslash is refused) and
    **case-sensitive**: ``Docs/`` does not match ``docs/``. Only the suffix is
    case-insensitive. ``docs/`` is a folder and all below it, ``docs`` a file or a folder, ``*``
    and ``?`` stay within one name, ``**`` as a whole name crosses folders, ``{a,b}`` is a choice
    (not nestable; ``{}`` matches nothing; a lone ``}`` is a plain character). No ``include``
    means every article file of those kinds. An exclusion always wins.
    """

    include: tuple[str, ...] = ()
    """Patterns of what to import; empty: every article file (``.md``, ``.rst``, ``.adoc``...)."""
    exclude: tuple[str, ...] = ()
    """Patterns of what to leave out; they win over ``include``."""

    @classmethod
    def of(cls, include: Sequence[str] = (), exclude: Sequence[str] = ()) -> Self:
        """Validate and normalise the patterns (blank, duplicate-free, bounded).

        Args:
            include: Patterns of what to import.
            exclude: Patterns of what to leave out.

        Returns:
            The selection.

        Raises:
            InvalidPathPatternError: There are too many patterns.
        """
        if len(include) + len(exclude) > _MAX_PATTERNS:
            raise InvalidPathPatternError(PatternProblem.TOO_MANY)
        return cls(
            include=tuple(dict.fromkeys(map(_clean_pattern, include))),
            exclude=tuple(dict.fromkeys(map(_clean_pattern, exclude))),
        )

    def covers(self, path: str) -> bool:
        """Tell whether this repo-relative path is inside the selected paths, whatever its suffix.

        Args:
            path: A repository path.

        Returns:
            True for a file ``include`` matches (any when it is empty) and ``exclude`` does not.
        """
        if any(_matches(_glob(p), path) for p in self.exclude):
            return False
        return not self.include or any(_matches(_glob(p), path) for p in self.include)

    def selects(self, path: str) -> bool:
        """Tell whether the file at this repo-relative path is an article.

        Args:
            path: A repository path.

        Returns:
            True for an article file the patterns select (``.txt``, ``.xml``: only a pattern
            naming the suffix).
        """
        lowered = path.lower()
        if not lowered.endswith(ARTICLE_SUFFIXES) or not self.covers(path):
            return False
        explicit = next((s for s in EXPLICIT_SUFFIXES if lowered.endswith(s)), "")
        if not explicit or not self.include:
            return not explicit
        # a pattern names the suffix when it matches the file but not one ending in anything else
        other = f"{path[: -len(explicit)]}.{'\0' * (len(explicit) - 1)}"
        return any(_matches(_glob(p), path) and not _matches(_glob(p), other) for p in self.include)
