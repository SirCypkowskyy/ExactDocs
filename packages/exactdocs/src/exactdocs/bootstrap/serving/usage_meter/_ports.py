"""The driving ports whose requests are counted."""

from dataclasses import dataclass

from exactdocs.catalog.ports.driving import GetArticle
from exactdocs.retrieval.ports.driving import (
    AnswerQuestion,
    QueryDocs,
    ReadChunk,
    SearchAllLibraries,
    SearchDocs,
    SearchDocsText,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CountedPorts:
    """The driving ports whose requests are counted, as the REST and MCP adapters get them."""

    get_article: GetArticle
    """Reads an article: a read."""
    read_chunk: ReadChunk
    """Reads a chunk: a read."""
    search_docs: SearchDocs
    """Searches one library: a search."""
    search_docs_text: SearchDocsText
    """Searches one library for ``search_docs``' text: a search."""
    search_all_libraries: SearchAllLibraries
    """Searches several libraries: a search."""
    query_docs: QueryDocs
    """``query-docs``: a search."""
    answer_question: AnswerQuestion
    """The answering agent: an answer."""
