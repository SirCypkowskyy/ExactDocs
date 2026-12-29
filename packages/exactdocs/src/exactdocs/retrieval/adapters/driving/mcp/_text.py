"""The text a model reads of a search: whole chunks, best first, within a budget."""

import math

from exactdocs.retrieval.adapters.driving._docs_text import one_line
from exactdocs.retrieval.constants._doubts import FALLBACK_NOTES
from exactdocs.retrieval.constants._queries import CHARS_PER_TOKEN, MORE_MATCHES, NOT_SHOWN
from exactdocs.retrieval.dtos import (
    RetrievalOut,
    SearchDocsTextResult,
)
from exactdocs.retrieval.models import (
    Packed,
    pack,
)
from exactdocs_kernel import NOTICE


def format_retrieval(retrieval: RetrievalOut) -> str:
    """Say in one line how a search ran: the result's ``retrieval`` for a reader of text.

    Args:
        retrieval: How the search ran.

    Returns:
        The mode, who chose it and the steps with their models, e.g. ``mode hybrid (library):
        full_text + vectors (bge-small) + fusion``, then ``; instead of hybrid_hyde:
        llm_unavailable`` when a cheaper mode answered, or the reason alone when nothing reranked,
        and ``; weak match`` when the reranker's best score is under its threshold.
    """
    steps = " + ".join(f"{s.step} ({s.model})" if s.model else s.step for s in retrieval.steps)
    line = f"mode {retrieval.mode} ({retrieval.source}): {steps}"
    if retrieval.weak_match:
        line += "; weak match"
    if retrieval.fallback_reason is None:
        return line
    instead = f"instead of {retrieval.wanted}: " if retrieval.wanted else ""
    return f"{line}; {instead}{retrieval.fallback_reason}"


def _not_shown(content: str) -> str:
    """The end of a result's line when its chunk does not fit.

    Args:
        content: The chunk's text.

    Returns:
        `` not shown, about N tokens``.
    """
    return f" not shown, about {math.ceil(len(content) / CHARS_PER_TOKEN)} tokens"


def _search_lines(searched: SearchDocsTextResult) -> tuple[str, list[str]]:
    """The head line of a search's text, and each result's line without its chunk.

    Paths and headings are untrusted repository text, flattened to one line. A result's line ends
    with its source link while the links, best first, fit the budget with every line listed. The
    words missing and the related libraries come before the links, each when it fits too: a query
    may hold a word of 1,000 characters.

    Args:
        searched: The search.

    Returns:
        The head, and the results' lines in the search's rank.
    """
    found = searched.found
    head = (
        f"{len(found.results)} results from {one_line(found.library)} version "
        f"{one_line(found.version)} (commit {found.commit_sha}, "
        f"{format_retrieval(found.retrieval)})."
    )
    if not found.coverage.complete:
        head += f" {MORE_MATCHES}"
    if note := FALLBACK_NOTES.get(found.retrieval.fallback_reason or ""):
        head += f" {note}"
    lines = [
        f"{place}. {one_line(' > '.join([r.result.article_path, *r.result.heading_path]))} "
        f"[chunk {r.result.chunk_id}, part {r.result.position + 1} of {r.result.total}]"
        for place, r in enumerate(searched.ranked, 1)
    ]
    room = searched.token_budget * CHARS_PER_TOKEN - _overhead(searched, head, lines)
    doubts = []
    if found.missing_words:
        words = ", ".join(one_line(word) for word in found.missing_words)
        doubts.append(f" None of these results holds: {words}. They may not answer that part.")
    if found.related_libraries:
        others = ", ".join(one_line(library) for library in found.related_libraries)
        doubts.append(f" Other libraries from the same repository: {others}.")
    for doubt in doubts:
        if len(doubt) <= room:
            head += doubt
            room -= len(doubt)
    for i, r in enumerate(searched.ranked):
        link = f" {one_line(r.result.source_url)}" if r.result.source_url else ""
        if len(link) <= room:
            lines[i] += link
            room -= len(link)
    return head, lines


def _overhead(searched: SearchDocsTextResult, head: str, lines: list[str]) -> int:
    """The characters of a search's text besides its chunks, every result listed as not shown.

    Args:
        searched: The search.
        head: Its head line.
        lines: Each result's line.

    Returns:
        The size, the notice block and the blank lines between blocks included.
    """
    listed = [line + _not_shown(r.content) for line, r in zip(lines, searched.ranked, strict=True)]
    return sum(len(block) + 2 for block in [NOTICE, head, *listed, NOT_SHOWN])


def search_packing(searched: SearchDocsTextResult) -> list[Packed]:
    """Which chunks ``format_search`` carries whole, in the search's rank: ``pack``'s rule.

    The budget covers what the model reads, as a ``query-docs`` answer's does: the notice block,
    the head, every result's line as if it were not shown, and ``NOT_SHOWN``.

    Args:
        searched: The search.

    Returns:
        ``Packed.WHOLE`` for each chunk the text carries whole; any other is listed.
    """
    head, lines = _search_lines(searched)
    return pack(
        [(len(r.content) + 1, 0) for r in searched.ranked],
        searched.token_budget * CHARS_PER_TOKEN,
        overhead=_overhead(searched, head, lines),
        whole_first=searched.whole_first,
    )


def format_search(searched: SearchDocsTextResult) -> str:
    """The text a model reads of a search: whole chunks, best first, within a budget (#748).

    The results come in the search's rank, best first whatever their article. Which chunks come
    whole is ``search_packing``'s; one that does not is listed with its chunk ID. A result has
    its source link (#1198) while the links fit the budget. No null fields or highlight offsets:
    the structured content keeps those. The chunks are verbatim.

    Args:
        searched: The search, its chunks and its budget.

    Returns:
        The text of the tool's second content block.
    """
    head, lines = _search_lines(searched)
    packed = search_packing(searched)
    blocks = [head]
    for line, r, what in zip(lines, searched.ranked, packed, strict=True):
        blocks.append(
            f"{line}\n{r.content}" if what is Packed.WHOLE else line + _not_shown(r.content)
        )
    if any(what is not Packed.WHOLE for what in packed):
        blocks.append(NOT_SHOWN)
    return "\n\n".join(blocks)
