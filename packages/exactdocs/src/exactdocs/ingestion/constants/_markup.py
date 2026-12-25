"""Constants of writing other markups as Markdown: the writer the converters share, and DocBook's.

The DocBook XML converter's (#753) follow the writer's (reStructuredText, AsciiDoc and DocBook use
those).
"""

import re
from typing import Final

from exactdocs.ingestion.constants._asciidoc import ASCIIDOC_SUFFIXES
from exactdocs.ingestion.constants._restructuredtext import RESTRUCTUREDTEXT_SUFFIXES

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

_DOCBOOK_SUFFIXES: Final[tuple[str, ...]] = (".sgml", ".xml")
"""File suffixes of DocBook XML articles (an ``.xml`` file only when a path names it)."""
CONVERTED_SUFFIXES: Final[tuple[str, ...]] = (
    *RESTRUCTUREDTEXT_SUFFIXES,
    *ASCIIDOC_SUFFIXES,
    *_DOCBOOK_SUFFIXES,
)
"""File suffixes of articles in another markup (reStructuredText, AsciiDoc, DocBook): a
``MarkupConverter`` writes them as Markdown before they are chunked."""
_MARKUP_NAMES: Final[dict[str, str]] = {
    **dict.fromkeys(("rst", "txt"), "reStructuredText"),
    **dict.fromkeys(("adoc", "asciidoc"), "AsciiDoc"),
    **dict.fromkeys(("sgml", "xml"), "DocBook"),
}
"""Each converted suffix (without its dot) and its markup's name in words for users."""
_DOCBOOK_VERSION: Final[int] = 2
"""Bump on any change to how DocBook is written as Markdown: it is part of a converted article's
key, so every such article is converted and chunked again at its next import."""
_MAX_HEADING_LEVEL: Final[int] = 6
"""Markdown's deepest heading; deeper sections are shown at this level."""
_MAX_EXPANDED: Final[int] = 2 * 2**20
"""How many characters entity references may put into one article; past that they stay as
written, so entities that name each other cannot multiply the text."""
_MAX_ENTITY_DEPTH: Final[int] = 8
"""How deep an entity's text may name other entities before the rest stays as written."""
_MAX_ELEMENT_DEPTH: Final[int] = 32
"""How deeply a file's elements may nest (PostgreSQL's deepest page: 16); a deeper file is
imported as plain text, so the writing stays linear."""
_MAX_WRITTEN: Final[int] = 4 * 2**20
"""The most characters a file's Markdown may have; a longer one is imported as plain text."""
_MAX_COLUMNS: Final[int] = 64
"""The widest table written as a pipe table; a wider one is written as its rows' text."""
_MAX_DIGITS: Final[int] = 9
"""The longest number an attribute may hold (``startingnumber``, ``morerows``); a longer one counts
as none."""
_NOT_IN_TARGET: Final[re.Pattern[str]] = re.compile(r"[\s<>()]", re.ASCII)
"""What a link's or an image's address cannot hold as it is; the words are written without it."""

_DOCTYPE_START: Final[re.Pattern[str]] = re.compile(r"<!DOCTYPE\b", re.IGNORECASE)
"""Where a document type declaration starts."""
_ENTITY_DECLARATION: Final[re.Pattern[str]] = re.compile(
    r"<!ENTITY\s+([A-Za-z_][\w.-]*)\s+(?:\"([^\"]*)\"|'([^']*)')\s*>"
)
"""An internal general entity: ``<!ENTITY name "text">``; ``SYSTEM`` and ``%`` ones do not match."""
_DECLARATION: Final[re.Pattern[str]] = re.compile(
    r"<!ENTITY\s+(?P<parameter>%\s+)?(?P<name>[A-Za-z_][\w.-]*)\s+"
    r"(?:(?:SYSTEM|PUBLIC\s+(?:\"[^\"]*\"|'[^']*'))\s+(?P<file>\"[^\"]*\"|'[^']*')"
    r"|(?P<value>\"[^\"]*\"|'[^']*'))\s*>|%(?P<reference>[A-Za-z_][\w.-]*);"
)
"""Any entity declaration (an unparsed one, ``NDATA``, excepted) or parameter entity reference."""
_DOCTYPE_ROOT: Final[re.Pattern[str]] = re.compile(r"\s+(?:[\w.-]+:)?([\w.-]+)")
"""The root element a DOCTYPE names, after ``<!DOCTYPE``."""
_MAX_INDEXED: Final[int] = 64 * 2**20
"""Characters a version's entities, and its elements with an ``id``, may each take in the index."""
_INDEXED_NAME: Final[int] = 100
"""What a name costs in the index besides its text, for each folder it is found from."""
_MAX_FOLDERS: Final[int] = 32
"""How many folders above a file, counted from the root, its names are looked for in."""
_DECLARATION_OPENING: Final[re.Pattern[str]] = re.compile(r"<!ENTITY\s")
"""Where any entity declaration (internal, external, parameter) starts: a file of only these and
parameter entity references (PostgreSQL's ``filelist.sgml``) is no DocBook."""
_DECLARATION_STOP: Final[re.Pattern[str]] = re.compile(r"[\"'>]")
"""What a declaration's text stops at: a quote opening a literal, or its closing ``>``."""
_PARAMETER_REFERENCE: Final[re.Pattern[str]] = re.compile(r"%[A-Za-z_][\w.-]*;")
"""A parameter entity reference: ``%name;``."""
_XML_DECLARATION: Final[re.Pattern[str]] = re.compile(r"^\ufeff?\s*<\?xml\s[^>]*\?>")
"""The XML declaration at a file's start (``<?xml version="1.0"?>``)."""
_FRAGMENT: Final[str] = "exactdocs-fragment"
"""The element a file's text is parsed inside, so a file of several sections (an entity's text
that PostgreSQL includes in a chapter) parses too."""
_COMMENT: Final[tuple[str, str]] = ("<!--", "-->")
"""How a comment opens and closes."""
_PROTECTED: Final[tuple[tuple[str, str], ...]] = (_COMMENT, ("<![CDATA[", "]]>"))
"""How comments and CDATA sections open and close: their ``&`` is not a reference."""
_REFERENCE: Final[re.Pattern[str]] = re.compile(r"&([A-Za-z_][\w.-]*);")
"""A general entity reference: ``&name;`` (character references ``&#...;`` do not match)."""
_XML_PREDEFINED: Final[frozenset[str]] = frozenset({"lt", "gt", "amp", "quot", "apos"})
"""The entities XML itself defines; the parser reads them."""
_NAMESPACE: Final[re.Pattern[str]] = re.compile(r"^\{[^}]*\}")
"""An element name's namespace part, as ElementTree writes it (``{http://...}chapter``)."""
_SPACE: Final[re.Pattern[str]] = re.compile(r"[ \t\r\n]+")
"""A run of XML white space, one space in running text (a no-break space is a character)."""

# fmt: off
_ROOTS: Final[frozenset[str]] = frozenset({
    "appendix", "article", "bibliography", "book", "chapter", "colophon", "glossary", "index",
    "part", "partintro", "preface", "refentry", "reference", "refsect1", "refsect2", "refsect3",
    "refsection", "sect1", "sect2", "sect3", "sect4", "sect5", "section", "set", "setindex",
    "simplesect",
})
# fmt: on
"""Root elements of a DocBook file; a file with another root is no DocBook and is skipped."""
_XML_ID: Final[str] = "{http://www.w3.org/XML/1998/namespace}id"
"""``xml:id``, as ElementTree writes it."""
_SECTIONS: Final[frozenset[str]] = _ROOTS - {"partintro"} | {
    "refsynopsisdiv",
    "glossdiv",
    "bibliodiv",
}
"""Elements whose title becomes a heading: one level deeper than the section around them."""
_DROPPED: Final[frozenset[str]] = frozenset(
    {
        "anchor",
        "bookinfo",
        "articleinfo",
        "chapterinfo",
        "appendixinfo",
        "prefaceinfo",
        "partinfo",
        "referenceinfo",
        "refentryinfo",
        "refmeta",
        "sectioninfo",
        "sect1info",
        "sect2info",
        "sect3info",
        "info",
        "indexterm",
        "remark",
        "title",
        "titleabbrev",
        "subtitle",
    }
)
"""Elements written as nothing: metadata, index terms, comments for authors, titles (each is
written with what it names)."""
_VERBATIM: Final[frozenset[str]] = frozenset(
    {"programlisting", "screen", "synopsis", "literallayout", "address", "funcsynopsisinfo"}
)
"""Elements whose text is kept exactly, as a fenced code block."""
_SYNTAX_MARKS: Final[dict[str, tuple[str, str]]] = {"opt": ("[", "]"), "req": ("{", "}")}
"""How a command synopsis marks an ``arg`` or ``group`` by its ``choice``; ``plain``: unmarked."""
_SYNOPSES: Final[frozenset[str]] = frozenset({"cmdsynopsis", "funcsynopsis"})
"""Structured synopses, written as a code block of their words."""
_ADMONITIONS: Final[dict[str, str]] = {
    "note": "NOTE",
    "tip": "TIP",
    "important": "IMPORTANT",
    "warning": "WARNING",
    "caution": "CAUTION",
}
"""DocBook's admonitions and the GitHub alert each becomes."""
_LISTS: Final[dict[str, str]] = {
    "itemizedlist": "listitem",
    "orderedlist": "listitem",
    "procedure": "step",
    "substeps": "step",
    "simplelist": "member",
}
"""Lists written as Markdown lists, with the element of each of their items."""
_ORDERED: Final[frozenset[str]] = frozenset({"orderedlist", "procedure", "substeps"})
"""Lists whose items are numbered."""
_TERM_LISTS: Final[dict[str, tuple[str, str, str]]] = {
    "variablelist": ("varlistentry", "term", "listitem"),
    "glosslist": ("glossentry", "glossterm", "glossdef"),
    "glossary": ("glossentry", "glossterm", "glossdef"),
    "glossdiv": ("glossentry", "glossterm", "glossdef"),
    "segmentedlist": ("seglistitem", "seg", ""),
    "qandaset": ("qandaentry", "question", "answer"),
    "qandadiv": ("qandaentry", "question", "answer"),
}
"""Lists of terms, each with its entry, term and definition elements: each entry becomes a list
item, its terms in bold."""
_TABLES: Final[frozenset[str]] = frozenset({"table", "informaltable"})
"""Tables, written as pipe tables."""
_CELLS: Final[frozenset[str]] = frozenset({"entry", "entrytbl", "td", "th"})
"""A table's cells; a table inside one (``entrytbl``) is flattened to text like any cell."""
_BIBLIOGRAPHY: Final[frozenset[str]] = frozenset({"biblioentry", "biblioset", "bibliolist"})
"""Bibliography entries made of fields, and lists of entries."""
_MIXED_ENTRIES: Final[frozenset[str]] = frozenset({"bibliomixed", "bibliomset"})
"""Bibliography entries written as running text: their titles stay where they are, in italics."""
_SEES: Final[dict[str, str]] = {"glosssee": "See", "glossseealso": "See also"}
"""A glossary's references to other terms, and the words DocBook shows before the term."""
_ALTERNATIVES: Final[frozenset[str]] = frozenset({"textobject", "alt", "caption"})
"""What an image without a file is written as."""
_TITLED: Final[frozenset[str]] = frozenset(
    {"example", "informalexample", "figure", "informalfigure", "formalpara", "sidebar", "equation"}
    | _BIBLIOGRAPHY
)
"""Blocks whose title, if any, is written in bold before their content."""
_IMAGES: Final[frozenset[str]] = frozenset(
    {"mediaobject", "inlinemediaobject", "imageobject", "imagedata", "graphic", "inlinegraphic"}
)
"""Elements that hold an image (its file in ``fileref``)."""
_QUOTES: Final[frozenset[str]] = frozenset({"blockquote", "epigraph"})
"""Blocks written as Markdown quotes."""
_PARAGRAPHS: Final[frozenset[str]] = frozenset({"para", "simpara", "attribution"})
"""Paragraphs: their running text, cut around the blocks DocBook allows inside a ``para``."""
# fmt: off
_CODE: Final[frozenset[str]] = frozenset({
    "classname", "command", "computeroutput", "constant", "envar", "errorcode", "errorname",
    "exceptionname", "filename", "function", "interfacename", "keycap", "keycombo", "literal",
    "markup", "methodname", "option", "parameter", "prompt", "property", "returnvalue", "sgmltag",
    "structfield", "structname", "symbol", "systemitem", "tag", "token", "type", "userinput",
    "varname",
})
# fmt: on
"""Inline elements written as code: names a reader types or searches for exactly."""
_ITALIC: Final[frozenset[str]] = frozenset(
    {
        "citetitle",
        "emphasis",
        "firstterm",
        "foreignphrase",
        "glossterm",
        "replaceable",
        "wordasword",
    }
)
"""Inline elements written in italics (``emphasis`` with a ``bold`` or ``strong`` role: bold)."""
_BOLD_ROLES: Final[frozenset[str]] = frozenset({"bold", "strong"})
"""``emphasis`` roles written in bold."""
_INLINE: Final[frozenset[str]] = (
    _CODE
    | _ITALIC
    | {
        "abbrev",
        "acronym",
        "application",
        "author",
        "citation",
        "citerefentry",
        "co",
        "coref",
        "database",
        "email",
        "footnote",
        "footnoteref",
        "guibutton",
        "guilabel",
        "guimenu",
        "guimenuitem",
        "hardware",
        "inlinegraphic",
        "inlinemediaobject",
        "lineannotation",
        "link",
        "manvolnum",
        "menuchoice",
        "optional",
        "orgname",
        "personname",
        "phrase",
        "productname",
        "productnumber",
        "quote",
        "refentrytitle",
        "subscript",
        "superscript",
        "trademark",
        "ulink",
        "xref",
    }
)
"""Elements that are part of running text, whatever they hold."""
_BLOCKS: Final[frozenset[str]] = (
    _VERBATIM
    | _SYNOPSES
    | frozenset(_ADMONITIONS)
    | frozenset(_LISTS)
    | frozenset(_TERM_LISTS)
    | _TABLES
    | _TITLED
    | _QUOTES
    | _PARAGRAPHS
    | frozenset(_SEES)
    | {"mediaobject", "bridgehead", "refnamediv", "bibliomixed"}
)
"""Elements that are blocks of their own, even inside a ``para``."""
