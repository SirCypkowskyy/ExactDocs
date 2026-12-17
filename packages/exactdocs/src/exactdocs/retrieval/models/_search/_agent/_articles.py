"""The articles the agentic explorer lists and reads, its reads, and the chunks it picks."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleEntry:
    """An article of the version the agentic explorer browses: where it is and its title."""

    path: str
    """The article's path in the version."""
    title: str
    """Its title, untrusted repository text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedArticles:
    """A page of a version's article list, and the manifest the catalog served it from."""

    manifest_id: str
    """The manifest the list was read from (the version's active one when it was read)."""
    articles: tuple[ArticleEntry, ...]
    """The articles."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedArticle:
    """An article's Markdown, and the manifest the catalog served it from."""

    manifest_id: str
    """The manifest it was read from (the version's active one when it was read)."""
    content: str
    """Its Markdown, verbatim."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentRead:
    """One read of the agentic explorer, as its trace records it (#99).

    It says where the read was bound and where what it served came from; never its arguments or
    the text read. The eval suite checks every read of every agentic run against the version the
    question asked for (docs/evals/suite.md); with telemetry on, each read is also an event of the
    run's trace.
    """

    search: str
    """The search the agent ran for (``search_docs``, ``query_docs``)."""
    tool: str
    """The read function (``read_chunk``, ``search_docs``...)."""
    pinned_version: str
    """``<library>/<ref>`` the read was bound to: the version searched."""
    pinned_manifest: str
    """The manifest the read was bound to."""
    served_versions: tuple[str, ...] = ()
    """``<library>/<ref>`` of each version what the read returned to the agent came from, once
    each; empty when it returned nothing."""
    served_manifests: tuple[str, ...] = ()
    """Each manifest what it returned came from, once each."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleText:
    """An article's Markdown as the agentic explorer reads it, possibly cut."""

    path: str
    """The article's path in the version."""
    content: str
    """Its text, verbatim, at most ``AGENT_READ_CHARS`` characters."""
    truncated: bool
    """True when the text was cut."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentPick:
    """A chunk the agentic explorer answers with, and why (its own words, untrusted)."""

    chunk_id: str
    """The chunk ID as the model wrote it; checked against the pinned version before use."""
    justification: str
    """Why the chunk answers the question."""
