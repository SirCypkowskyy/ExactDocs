"""Checks and compares the repository paths of articles."""

import heapq
import re
from collections.abc import Sequence
from difflib import SequenceMatcher, get_close_matches

from exactdocs.catalog.constants import MAX_CLOSE_MATCHES, MIN_PLURAL_WORD
from exactdocs.catalog.errors import InvalidArticlePathError


def check_path(path: str) -> None:
    """Refuse a path that is not relative and normalized.

    Args:
        path: A repository path.

    Raises:
        InvalidArticlePathError: It is empty or has an empty, ``.`` or ``..`` part.
    """
    if not path or any(part in {"", ".", ".."} for part in path.split("/")):
        raise InvalidArticlePathError(path)


def close_paths(wanted: str, paths: Sequence[str], limit: int = MAX_CLOSE_MATCHES) -> list[str]:
    """The paths of a version closest to ``wanted``, which it does not have; never empty for none.

    In order: the same file name elsewhere, near typos, then the paths sharing the most words with
    it (its file name's words count double), then, when no word is shared, the paths most like it
    character by character. A version with any path always gets some (#573: an agent that guessed
    a path learns what the version has instead of only that the guess is wrong).

    Args:
        wanted: The path asked for.
        paths: The paths that exist.
        limit: The most paths returned.

    Returns:
        The closest paths, best first, without repeats; empty only when ``paths`` is.
    """
    name = wanted.rsplit("/", 1)[-1]
    same_name = sorted(p for p in paths if p.rsplit("/", 1)[-1] == name)
    # A typo changes a path a little: skip the (slow) fuzzy match for paths of another size.
    near = [p for p in paths if abs(len(p) - len(wanted)) <= max(3, len(wanted) * 3 // 10)]
    typos = get_close_matches(wanted, near, n=limit, cutoff=0.7)
    found = list(dict.fromkeys([*same_name, *typos]))
    if len(found) < limit:
        found += [p for p in _sharing_words(wanted, paths, limit) if p not in found]
    if not found:  # no word in common: the paths most like it, character by character
        found = heapq.nlargest(
            limit, sorted(paths), key=lambda p: SequenceMatcher(None, wanted, p).quick_ratio()
        )
    return found[:limit]


def _path_words(path: str) -> tuple[frozenset[str], frozenset[str]]:
    """Split a path into its words, without the file extension, a plural ``s`` dropped.

    ``models_orm_mode.md`` and ``docs/usage/model.md`` share ``model``; case, ``_``, ``-``, ``.``
    and camelCase all split words.

    Args:
        path: A repository path.

    Returns:
        The words of the whole path and those of its file name.
    """

    def words(text: str) -> frozenset[str]:
        """Return the distinct normalized words of a text.

        Args:
            text: Part of a path.

        Returns:
            Its words, lower case, a trailing ``s`` dropped from words of
            ``MIN_PLURAL_WORD`` letters or more.
        """
        split = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)
        lowered = (w.lower() for w in split)
        return frozenset(
            w[:-1] if len(w) >= MIN_PLURAL_WORD and w.endswith("s") else w for w in lowered
        )

    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    folder = path.rsplit("/", 1)[0] if "/" in path else ""
    name = words(stem)
    return words(folder) | name, name


def _sharing_words(wanted: str, paths: Sequence[str], limit: int) -> list[str]:
    """Rank the paths that share a word with ``wanted``: most shared first (file name's double).

    Ties go to the more similar file name, then to the shorter, then to the smaller path.

    Args:
        wanted: The path asked for.
        paths: The paths that exist.
        limit: The most paths returned.

    Returns:
        At most ``limit`` paths that share a word with it, best first.
    """
    words, name_words = _path_words(wanted)
    if not words:
        return []
    stem = wanted.rsplit("/", 1)[-1]
    scored: list[tuple[int, str]] = []
    for path in paths:
        theirs, their_name = _path_words(path)
        shared = len(words & theirs) + len(name_words & their_name)
        if shared:
            scored.append((shared, path))
    best = heapq.nlargest(limit * 4, scored, key=lambda s: (s[0], -len(s[1])))
    best.sort(
        key=lambda s: (
            -s[0],
            -SequenceMatcher(None, stem, s[1].rsplit("/", 1)[-1]).ratio(),
            len(s[1]),
            s[1],
        )
    )
    return [path for _, path in best[:limit]]
