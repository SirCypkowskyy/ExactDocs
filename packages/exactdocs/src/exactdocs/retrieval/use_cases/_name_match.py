"""Match the name an agent typed to the libraries of the catalog."""

import re
import unicodedata
from collections.abc import Sequence

from exactdocs.retrieval.constants._queries import MAX_NAME_CANDIDATES, STOP_WORDS
from exactdocs.retrieval.errors import AmbiguousLibraryNameError, UnknownLibraryNameError
from exactdocs.retrieval.models import Candidate, CatalogLibrary, NameMatch


def _squash(text: str) -> str:
    """Lowercase, letters and digits only: ``Next.js`` and ``nextjs`` and ``next-js`` agree.

    Args:
        text: A name.

    Returns:
        Its letters and digits, case-folded.
    """
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def _words(text: str) -> set[str]:
    """Split a text into its distinct case-folded words.

    Args:
        text: A name, title or description.

    Returns:
        The words.
    """
    return {w for w in re.split(r"[^\w]+", unicodedata.normalize("NFKC", text).casefold()) if w}


def _match_once(name: str, library: CatalogLibrary) -> NameMatch | None:
    """Try the tiers best first, each only when the better ones failed (the description is dear).

    Args:
        name: The name, as written or without stop words.
        library: The library.

    Returns:
        The best tier that holds, or ``None``.
    """
    wanted = _squash(name)
    if not wanted:
        return None
    names = [_squash(library.id.rsplit("/", 1)[-1]), _squash(library.title)]
    words = _words(name)
    tiers = [
        (NameMatch.ID, lambda: wanted == _squash(library.id)),
        (NameMatch.EXACT, lambda: wanted in names),
        (NameMatch.PREFIX, lambda: any(n.startswith(wanted) for n in names)),
        (
            NameMatch.PART,
            lambda: (
                any(wanted in n for n in [*names, _squash(library.id)])
                or words <= _words(f"{library.id} {library.title}")
            ),
        ),
        (NameMatch.DESCRIPTION, lambda: words <= _words(library.description)),
    ]
    return next((tier for tier, holds in tiers if holds()), None)


def name_match(name: str, library: CatalogLibrary) -> NameMatch | None:
    """Match a library name against ID, title and description in memory; ``None`` is no match.

    The name is tried as written and without ``STOP_WORDS``; the better match counts. A name with
    no letter or digit matches nothing. Ties are broken by ``rank_matches``.

    Args:
        name: The library name the agent wrote.
        library: The library.

    Returns:
        How well the name matches, or ``None``.
    """
    kept = " ".join(w for w in re.split(r"[^\w]+", name) if w and w.casefold() not in STOP_WORDS)
    found = [m for n in {name, kept} if (m := _match_once(n, library)) is not None]
    return min(found, default=None)


def rank_matches(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Order candidates, best first, by these rules in order.

    1. A library named by its ID comes first, whatever the query finds.
    2. A name found in the ID or title beats one found only in the description.
    3. An exact or prefix name beats a mere part of a name (``react`` before ``preact``).
    4. Within that, a library with hits for the query beats one without.
    5. A closer name match (exact, then prefix).
    6. More hits.
    7. The library ID, so equal candidates always come out in the same order.

    Args:
        candidates: The libraries whose name matched.

    Returns:
        The candidates, best first.
    """

    def key(c: Candidate) -> tuple[int, int, int, int, int, int, str]:
        """Sort key of a candidate: the rules above, in order.

        Args:
            c: The candidate.

        Returns:
            A tuple that sorts the better candidate first.
        """
        return (
            int(c.match is not NameMatch.ID),
            int(c.match is NameMatch.DESCRIPTION),
            int(c.match >= NameMatch.PART),
            int(c.hits == 0),
            c.match,
            -c.hits,
            c.library.id,
        )

    return sorted(candidates, key=key)


def named_library(name: str, candidates: Sequence[Candidate]) -> CatalogLibrary:
    """Pick the one library a name means, where a tool wanted its ID (#573).

    The name means a library when it is the only one at the best tier of ``name_match`` (an ID
    or exact name beats a prefix, a prefix beats a part), or when it is the only match at all. A
    match on the description alone never picks one of several libraries.

    Args:
        name: The name as the caller wrote it.
        candidates: The libraries whose name matched, with how (``hits`` are not used).

    Returns:
        The library.

    Raises:
        UnknownLibraryNameError: No library matches.
        AmbiguousLibraryNameError: Several match equally well; the error lists their IDs.
    """
    if not candidates:
        raise UnknownLibraryNameError(name)
    ranked = rank_matches(candidates)
    best = [c for c in ranked if c.match is ranked[0].match]
    if len(ranked) == 1 or (len(best) == 1 and best[0].match < NameMatch.DESCRIPTION):
        return ranked[0].library
    raise AmbiguousLibraryNameError(name, [c.library.id for c in ranked[:MAX_NAME_CANDIDATES]])
