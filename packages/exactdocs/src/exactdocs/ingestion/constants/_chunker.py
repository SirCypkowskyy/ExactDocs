"""Constants of chunking: parser and chunker versions, chunking defaults, the Markdown chunker."""

import re
from typing import Final, Literal

_LINE: Final[re.Pattern[str]] = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
"""Markdown-it numbers lines by , and only (not U+2028, U+0085 and the like)"""
_ADMONITION_MARKER: Final[re.Pattern[str]] = re.compile(r'!!! ?[\w-]+(?: +[\w-]+)*(?: +".*")? *$')
"""The first line of a MkDocs admonition, as Python-Markdown's ``admonition`` reads it: ``!!!``, its
type, any extra classes and an optional quoted title (#769). ``???`` and ``===`` are other
extensions."""
_CODE_INDENT: Final[int] = 4
"""Columns of indent that start an indented code block, and that an admonition's body takes."""
_ANCHOR_DROP: Final[re.Pattern[str]] = re.compile(r"[^\w\- ]")
"""Characters a heading anchor drops (as GitHub does)."""
_ATTRIBUTE_LIST: Final[re.Pattern[str]] = re.compile(
    r"\s*\{:?[ \t]*"
    r"(?:(?:#[\w.:-]+|\.[\w:-]+|[\w-]+=(?:\"[^\"]*\"|'[^']*'|[^\s{}\"']+))(?=[ \t}])[ \t]*)+"
    r"\}\s*$"
)
"""A heading's trailing attribute list: ``{ #id }`` (MkDocs attr_list), ``{#id}`` (Docusaurus),
``{: #id .class key=value }``. Only ids, classes and ``key=value`` count, so ``{}`` or ``{1, 2}``
stay text. Each item ends at a blank or the ``}``, so a run of characters splits into items one
way only (no exponential backtracking). The web reader's ``parse.ts`` has the same pattern."""
_ATTRIBUTE_ID: Final[re.Pattern[str]] = re.compile(r"(?<![^\s{:])#([\w.:-]+)")
"""An ``#id`` in an attribute list, not one inside a quoted value (the last one wins)."""
_LANGUAGE: Final[re.Pattern[str]] = re.compile(r"[\w+#-]+")
"""`python{1,3}` and `{.python}` both name python."""
_HTML_TAG: Final[re.Pattern[str]] = re.compile(
    r"<(/?)([A-Za-z][\w.:-]*)((?:[^<>\"'{}]|\"[^\"]*\"|'[^']*'|\{[^{}]*\})*)>"
)
"""An HTML or JSX tag: closing slash, name, then the attributes (quoted values and ``{...}``
expressions may hold ``>``), a self-closing one ending in ``/``."""
_BLOCK_TAGS: Final[frozenset[str]] = frozenset(
    {
        "address",
        "article",
        "aside",
        "audio",
        "blockquote",
        "center",
        "details",
        "dialog",
        "div",
        "dl",
        "fieldset",
        "figure",
        "footer",
        "form",
        "header",
        "main",
        "nav",
        "ol",
        "picture",
        "pre",
        "section",
        "table",
        "ul",
        "video",
    }
)
"""HTML tags a section is never split inside: block containers whose end tag is never left out
(unlike ``p``, ``li`` or ``td``). A JSX component (a capitalised name, as MDX's ``<Tabs>``) counts
too."""
_HTML_COMMENT: Final[re.Pattern[str]] = re.compile(r"<!--.*?-->", re.DOTALL)
"""An HTML comment: the tags in it do not count."""

# ---------------------------------------------------------------- versions and chunking settings
type ChunkerName = Literal["markdown"]
"""The chunkers ExactDocs has."""
PARSER_VERSION: Final[int] = 3
"""Bump on any change to the sanitizer or the parser. It feeds the chunking-config hash (E4-02), so
a fix here re-chunks stored articles instead of reusing stale chunk sets.
"""
CHUNKER_VERSION: Final[int] = 3
"""Bump on any change to how a chunker cuts articles. Like PARSER_VERSION it feeds the config hash.
"""
MERGED_HEADINGS_VERSION: Final[int] = 1
"""Bump on any change to the heading records of chunks that hold more than one heading (#251). It
feeds the hash of the configs that can merge headings (a split level above h6, or ``min_chars``),
so those libraries' chunk sets are cut again when they are next imported or re-chunked.
"""
MAX_HEADING_LEVEL: Final[int] = 6
"""Deepest Markdown heading level a chunking config may split at."""
DEFAULT_SPLIT_LEVEL: Final[int] = 3
"""The split level a library gets unless its settings name one: ``#`` to ``###`` start a chunk
(#381, after the retrieval benchmark: BM25's recall@5 81.7% against 79.8% at every heading). It
was ``MAX_HEADING_LEVEL`` before; libraries store their chunking, so changing it changes no
existing library."""
DEFAULT_MAX_CHARS: Final[int] = 4_000
"""The ``max_chars`` a library gets unless its settings name one: a chunk longer than this is cut
again at its deeper headings (#381). It was no bound before."""
DEFAULT_CHUNKER: Final[ChunkerName] = "markdown"
"""The chunker a library uses unless its settings name another."""
CHUNKERS: Final[frozenset[str]] = frozenset({DEFAULT_CHUNKER})
"""The chunkers a library can choose: ``markdown`` cuts at headings with markdown-it-py. Chonkie was
dropped (#27: its Markdown recipe needs the Hugging Face Hub and the network).
"""
MAX_CHUNK_CHARS: Final[int] = 1_000_000
"""Upper bound of ``min_chars``, ``max_chars`` and ``max_section_chars``: bigger is no bound at
all (a whole article)."""
DEFAULT_MAX_SECTION_CHARS: Final[int] = 8_000
"""Longest chunk the chunking makes by default, in characters, unless a single block is longer
(#141). About 2,000 tokens at retrieval's estimate of 4 characters per token, and the most of a
chunk retrieval sends a reranker or gives the search agent (``MAX_RERANK_DOCUMENT_CHARS``,
``AGENT_CHUNK_CHARS``), so neither cuts a default chunk. Dense text (1.5 characters per token)
stays within hosted embedding models' input (8,191 tokens for OpenAI's). It is in the config hash,
so changing it cuts every library again at its next import or re-chunk."""
