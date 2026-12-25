"""Constants of AsciiDoc articles and of their converter to Markdown (#752)."""

import operator
import re
from collections.abc import Callable
from typing import Any, Final, Literal

ASCIIDOC_SUFFIXES: Final[tuple[str, ...]] = (".adoc", ".asciidoc")
"""File suffixes of AsciiDoc articles."""
_CONVERTER_VERSION: Final[int] = 6
"""Bump on any change to how AsciiDoc is written as Markdown: it is part of a converted article's
key, so every such article is converted and chunked again at its next import."""
_MAX_HEADING_LEVEL: Final[int] = 6
"""Markdown's deepest heading; deeper sections are shown at this level."""
_MAX_NESTING: Final[int] = 16
"""How deep delimited blocks and lists may nest inside each other; deeper ones are kept as text."""
_MAX_ATTRIBUTE_PASSES: Final[int] = 4
"""How many times a line's ``{name}`` references are substituted (a value may name another)."""
_MAX_CONDITIONALS: Final[int] = 64
"""How deep ``ifdef``/``ifndef``/``ifeval`` blocks may nest."""
_MAX_COLUMNS: Final[int] = 64
"""The widest table written as a pipe table (and the largest cell repeat); a wider one is kept as
text."""
_MAX_INDENT: Final[int] = 16
"""The most spaces an include's ``indent`` puts before each line."""

type _Admonition = Literal["NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"]
"""AsciiDoc's admonition labels."""
_ADMONITIONS: Final[dict[_Admonition, str]] = {
    "NOTE": "NOTE",
    "TIP": "TIP",
    "IMPORTANT": "IMPORTANT",
    "WARNING": "WARNING",
    "CAUTION": "CAUTION",
}
"""AsciiDoc's admonition labels and the GitHub alert each becomes."""
_BUILTIN_ATTRIBUTES: Final[dict[str, str]] = {
    "amp": "&",
    "apos": "'",
    "asterisk": "*",
    "backslash": "\\",
    "backtick": "`",
    "blank": "",
    "brvbar": "¦",
    "caret": "^",
    "cpp": "C++",
    "deg": "°",
    "empty": "",
    "endsb": "]",
    "gt": ">",
    "ldquo": "\u201c",
    "lsquo": "\u2018",
    "lt": "<",
    "nbsp": "\u00a0",
    "plus": "+",
    "pp": "++",
    "quot": '"',
    "rdquo": "\u201d",
    "rsquo": "\u2019",
    "sp": " ",
    "startsb": "[",
    "tilde": "~",
    "two-colons": "::",
    "two-semicolons": ";;",
    "vbar": "|",
    "wj": "\u2060",
    "zwsp": "\u200b",
}
"""The attributes every AsciiDoc document has (Asciidoctor's character replacement attributes)."""

_ATTRIBUTE_ENTRY: Final[re.Pattern[str]] = re.compile(r"^:(!?)([\w][\w-]*)(!?):(?:[ \t]+(.*))?$")
"""``:name: value``, ``:name!:`` / ``:!name:`` (unset)."""
_ATTRIBUTE_REFERENCE: Final[re.Pattern[str]] = re.compile(r"(\\)?\{([\w][\w-]*)\}")
"""``{name}`` in text; ``\\{name}`` is written as is."""
_CONDITIONAL: Final[re.Pattern[str]] = re.compile(
    r"^(\\)?(ifdef|ifndef|ifeval|endif)::([^\[]*)\[(.*)\]$"
)
"""A preprocessor conditional: ``ifdef::a,b[]``, ``ifndef::a+b[]``, ``ifeval::[x == 1]``,
``endif::[]``, or the one-line ``ifdef::a[text]``."""
_EVAL: Final[re.Pattern[str]] = re.compile(r"^(.*?)(==|!=|<=|>=|<|>)(.*)$")
"""An ``ifeval`` expression: two values and a comparison."""
_INCLUDE: Final[re.Pattern[str]] = re.compile(r"^(\\)?include::([^\[\s][^\[]*)\[(.*)\]$")
"""``include::path[options]``."""
_TAG_MARKER: Final[re.Pattern[str]] = re.compile(r"\b(tag|end)::([\w.*-]+)\[\]")
"""A tagged region's start or end inside an included file (``// tag::name[]``)."""
_LINE_RANGE: Final[re.Pattern[str]] = re.compile(r"^\s*(-?\d+)\s*(?:\.\.\s*(-?\d*)\s*)?$")
"""One range of an include's ``lines`` option: ``3``, ``3..7``, ``3..-1``, ``3..``."""
_HEADING: Final[re.Pattern[str]] = re.compile(
    r"^(={1,6}|#{1,6})[ \t]+(\S.*?)(?:(?<![ \t])[ \t]+\1)?$"
)
"""A section title: ``== Title`` (or Markdown's ``## Title``)."""
_DELIMITER: Final[re.Pattern[str]] = re.compile(
    r"^(?:-{4,}|\.{4,}|\+{4,}|/{4,}|={4,}|\*{4,}|_{4,}|--|```.*|[|,:!]={3,})$"
)
"""A delimited block's opening or closing line."""
_VERBATIM: Final[frozenset[str]] = frozenset({"-", ".", "+", "/", "`"})
"""The first characters of delimiters whose content is not parsed (listing, literal, pass,
comment, fenced code): the preprocessor neither substitutes nor reads entries there."""
_BLOCK_ATTRIBUTES: Final[re.Pattern[str]] = re.compile(r"^\[(?![\[\]])(.*)\]$")
"""A block attribute list: ``[source,java]``, ``[NOTE]``, ``[cols="1,2"]``."""
_BLOCK_ANCHOR: Final[re.Pattern[str]] = re.compile(r"^\[\[([\w:.-]+)(?:,\s*(.*?))?\]\]$")
"""A block anchor: ``[[id]]`` or ``[[id,reference text]]``."""
_BLOCK_TITLE: Final[re.Pattern[str]] = re.compile(r"^\.([^\s.].*)$")
"""A block title: ``.Title``."""
_ADMONITION_PARAGRAPH: Final[re.Pattern[str]] = re.compile(
    r"^(NOTE|TIP|IMPORTANT|WARNING|CAUTION):[ \t]+(.*)$"
)
"""A paragraph that is an admonition: ``NOTE: text``."""
_LIST_ITEM: Final[re.Pattern[str]] = re.compile(r"^[ \t]*(\*{1,5}|-|\.{1,5}|\d{1,9}\.)[ \t]+(.*)$")
"""An unordered (``*``, ``-``) or ordered (``.``, ``1.``) list item."""
_CHECKBOX: Final[re.Pattern[str]] = re.compile(r"^\[([ xX*])\][ \t]+")
"""A checklist item's box."""
_CALLOUT_ITEM: Final[re.Pattern[str]] = re.compile(r"^<(\d+|\.)>[ \t]+(.*)$")
"""An item of a callout list (after a code block): ``<1> text``."""
_DESCRIPTION_ITEM: Final[re.Pattern[str]] = re.compile(
    r"^[ \t]*(.*?[^:;])(:{2,4}|;;)(?:[ \t]+(.*))?$"
)
"""A description list item: ``term:: definition`` (``:::``, ``::::`` and ``;;`` nest)."""
_BLOCK_MACRO: Final[re.Pattern[str]] = re.compile(r"^(image|video|audio|toc)::(.*?)\[(.*)\]$")
"""A block macro alone on its line."""
_BREAK: Final[re.Pattern[str]] = re.compile(r"^(?:'{3,}|-{3}|\*{3}|<{3,})$")
"""A thematic break (``'''``; Markdown's ``---``, ``***``) or a page break (``<<<``)."""
_CELL_SPECIFIER: Final[re.Pattern[str]] = re.compile(
    r"(?<=[ \t\n])(?:(\d+)\*)?(?:(?=[\d.])(\d+)?(?:\.(\d+))?\+)?[<^>]?(?:\.[<^>])?[adehlmsv]?\Z"
)
"""The specifier before a table cell's separator: ``2+``, ``3*``, ``a``, ``.2+^.^``... As in
Asciidoctor it follows a space or a tab, or starts its line, and ends at the separator."""
_ATTRIBUTE_ITEM: Final[re.Pattern[str]] = re.compile(
    r"((?:[^,\"']|\"[^\"]*\"|'[^']*')*(?:\"[^\"]*|'[^']*)?),"
)
"""One item of an attribute list (with a comma after it): up to a comma outside quotes. Only the
last quote of an item may be left open, so the pattern splits a run one way only (no ReDoS)."""
_SHORTHAND: Final[re.Pattern[str]] = re.compile(r"^[\w-]*[#.%][\w-]")
"""A block style with shorthands: ``#id``, ``.role``, ``%option`` (``source%linenums``)."""
_TABLE: Final[re.Pattern[str]] = re.compile(r"^[|,:!]={3,}$")
"""A table's delimiter: ``|===`` (``!===`` nested), ``,===`` (CSV), ``:===`` (DSV)."""
_SUBSTITUTED: Final[re.Pattern[str]] = re.compile(r"subs=\"?[^\"\]=]*(attributes|normal)")
"""Block attributes that ask a verbatim block for attribute substitution."""
_COLUMNS: Final[re.Pattern[str]] = re.compile(r"^\s*(?:(\d+)\*)?")
"""One entry of a ``cols`` attribute; ``3*`` repeats it."""
_LANGUAGE_TOKEN: Final[re.Pattern[str]] = re.compile(r"^[\w+#.-]{1,64}$")
"""A code block's language: what a Markdown fence's info string may carry."""

type _Spans = tuple[re.Pattern[str], tuple[tuple[re.Pattern[str], re.Pattern[str] | None], ...]]
"""Inline markup of one kind, for ``replace_spans``: where it may start, then each form with what
closes it (None: nothing has to). A closing pattern matches a few characters at most. A form that
reads a target of any length matches its group ``open`` when no text in brackets follows: then no
later start inside that target can match either."""
_BRACKET: Final[re.Pattern[str]] = re.compile(r"\]")
"""What closes a macro's text."""
_PASSTHROUGH: Final[_Spans] = (
    re.compile(r"(?=\+|pass:)"),
    (
        (re.compile(r"\+\+\+(.+?)\+\+\+"), re.compile(r"\+\+\+")),
        (re.compile(r"pass:[a-z,]*\[(.*?)\]"), _BRACKET),
        (
            re.compile(r"(?<![\w+])\+([^\s+](?:.*?[^\s+])?)\+(?![\w+])"),
            re.compile(r"(?<=[^\s+])\+(?![\w+])"),
        ),
    ),
)
"""Inline passthroughs: ``+++raw+++``, ``pass:[raw]``, ``+literal+``."""
_MONOSPACE: Final[_Spans] = (
    re.compile(r"(?=`)"),
    (
        (re.compile(r"``(.+?)``"), re.compile(r"``")),
        (
            re.compile(r"(?<![\w`\\])`([^\s`](?:.*?[^\s`])?)`(?![\w`])"),
            re.compile(r"(?<=[^\s`])`(?![\w`])"),
        ),
    ),
)
"""Monospace text: ``` ``text`` ``` anywhere, `` `text` `` at word boundaries."""
_CURVED_QUOTES: Final[_Spans] = (
    re.compile(r"(?=[\"']`)"),
    (
        (re.compile(r"\"`(.+?)`\""), re.compile(r"`\"")),
        (re.compile(r"'`(.+?)`'"), re.compile(r"`'")),
    ),
)
"""Curved quotes: ``"`text`"`` and ``'`text`'``."""
_STRONG: Final[_Spans] = (
    re.compile(r"(?<!\\)(?=\*)"),
    (
        (re.compile(r"\*\*(.+?)\*\*"), re.compile(r"\*\*")),
        (
            re.compile(r"(?<![\w*])\*([^\s*](?:.*?[^\s*])?)\*(?![\w*])"),
            re.compile(r"(?<=[^\s*])\*(?![\w*])"),
        ),
    ),
)
"""Bold text: ``**text**`` anywhere, ``*text*`` at word boundaries."""
_EMPHASIS: Final[_Spans] = (
    re.compile(r"(?<!\\)(?=_)"),
    (
        (re.compile(r"__(.+?)__"), re.compile(r"__")),
        (
            re.compile(r"(?<![\w_])_([^\s_](?:.*?[^\s_])?)_(?![\w_])"),
            re.compile(r"(?<=[^\s_])_(?![\w_])"),
        ),
    ),
)
"""Italic text: ``__text__`` anywhere, ``_text_`` at word boundaries."""
_MARKED: Final[_Spans] = (
    re.compile(r"(?<!\\)(?=[\[#])"),
    (
        (re.compile(r"(?:\[[^\[\]]*\])?##(.+?)##"), re.compile(r"##")),
        (
            re.compile(r"(?<![\w#])(?:\[[^\[\]]*\])?#([^\s#](?:.*?[^\s#])?)#(?![\w#])"),
            re.compile(r"(?<=[^\s#])#(?![\w#])"),
        ),
    ),
)
"""Highlighted or styled text: ``#text#``, ``[.role]#text#``."""
_XREF: Final[_Spans] = (
    re.compile(r"(?=<<|xref:)"),
    (
        (re.compile(r"<<([^<>,]+?)(?:,\s*(.+?))?>>"), re.compile(r">>")),
        (re.compile(r"xref:([^\s\[]++)(?:\[(.*?)\]|(?P<open>))"), _BRACKET),
    ),
)
"""A cross reference: ``<<id>>``, ``<<id,text>>``, ``<<file.adoc#id,text>>``,
``xref:file.adoc#id[text]``."""
_URL: Final[_Spans] = (
    re.compile(r"(?<![\w/\\])(?=link:|https?:|ftp:|mailto:)"),
    (
        (re.compile(r"link:([^\s\[]+)\[(.*?)\]"), _BRACKET),
        (re.compile(r"((?:https?|ftp|mailto):[^\s\[<>]+)\[(.*?)\]"), _BRACKET),
        (re.compile(r"(link:[^\s\[]+)"), None),
        (re.compile(r"((?:https?|ftp|mailto):[^\s\[<>]+)"), None),
    ),
)
"""A link: ``link:target[text]``, ``https://url[text]``, ``mailto:x[text]``, or a bare URL."""
_INLINE_IMAGE: Final[_Spans] = (
    re.compile(r"(?<![\w\\])(?=image:)"),
    ((re.compile(r"image:([^\s:\[][^\s\[]*+)(?:\[(.*?)\]|(?P<open>))"), _BRACKET),),
)
"""An inline image: ``image:path[alt]``."""
_INLINE_MACRO: Final[_Spans] = (
    re.compile(
        r"(?<![\w\\])(?=(?:kbd|btn|menu|footnote|footnoteref|anchor|indexterm2?|icon|stem"
        r"|latexmath|asciimath):)"
    ),
    ((re.compile(r"(\w+):([^\s\[]*+)(?:\[(.*?)\]|(?P<open>))"), _BRACKET),),
)
"""The other inline macros: keys, buttons, menus, footnotes, anchors, index terms, icons, math."""
_INLINE_ANCHOR: Final[re.Pattern[str]] = re.compile(r"\[\[\[?[\w:.-]+(?:,[^\[\]]*)?\]\]\]?")
"""An inline anchor ``[[id]]`` or bibliography anchor ``[[[id]]]``: not shown."""
_INDEX_TERM: Final[_Spans] = (
    re.compile(r"(?=\(\()"),
    (
        (re.compile(r"\({3}.*?\){3}()"), re.compile(r"\){3}")),
        (re.compile(r"\({2}(.+?)\){2}"), re.compile(r"\){2}")),
    ),
)
"""Index terms: ``(((hidden)))`` and ``((shown))``."""
_HARD_BREAK: Final[re.Pattern[str]] = re.compile(r"[ \t]\+$")
"""A line that ends in `` +``: a hard line break."""
_ESCAPED_MARK: Final[re.Pattern[str]] = re.compile(r"\\([*_`#+\[\]{}<>^~])")
"""A backslash that keeps the next character from being markup."""
_COMPARISONS: Final[dict[str, Callable[[Any, Any], bool]]] = {
    "==": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
"""The comparisons of an ``ifeval`` expression."""
_HARD_BREAK_MARK: Final[str] = "\x03"
"""Stands in for a hard line break until the paragraph is joined."""
_PLACEHOLDER: Final[str] = "\x00{}\x00"
"""Stands in for an inline piece already written as Markdown while the rest is converted."""
_PLACEHOLDERS: Final[re.Pattern[str]] = re.compile(r"\x00(\d+)\x00")
"""Finds the stand-ins again."""
_ID_DROP: Final[re.Pattern[str]] = re.compile(r"[^\w]+")
"""What an auto-generated section ID (``_section_title``) drops."""
_MARK: Final[str] = "\x01"
"""Starts a line the preprocessor hands the block parser: an attribute the blocks read."""
_XREF_PLACEHOLDER: Final[str] = "\x02{}\x02"
"""Stands in for a cross reference until every section's anchor is known."""
_XREF_MARK: Final[re.Pattern[str]] = re.compile(r"\x02(\d+)\x02")
"""Finds the cross references' stand-ins again."""
_CURVED: Final[dict[str, str]] = {'"': "\u201c{}\u201d", "'": "\u2018{}\u2019"}
"""Curved double and single quotes around ``{}``."""
