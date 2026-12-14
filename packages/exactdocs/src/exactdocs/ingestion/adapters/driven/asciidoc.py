"""AsciiDoc articles, converted to the Markdown the chunker and the reader take (#752).

Nothing is executed and nothing is fetched: the file is read in two passes, as Asciidoctor does.

The preprocessor works line by line:

- ``include::path[]`` reads another file of the repository through ``IncludedFiles`` (relative
  to the including file, ``{attribute}`` references substituted), with its ``lines``, ``tag`` /
  ``tags``, ``leveloffset`` and ``indent`` options, at most ``MAX_INCLUDE_DEPTH`` deep; a file
  that cannot be read is named in the article and in its problems (``opts=optional``: silently);
- ``ifdef``, ``ifndef`` and ``ifeval`` keep or drop what they enclose;
- attribute entries (``:name: value``) are read in document order and ``{name}`` references are
  substituted in text, titles and blocks that ask for it (``subs="attributes+"``); an attribute
  that is not defined stays as written;
- comments (``//``, ``////``) are dropped.

The block parser then writes CommonMark (plus tables and GitHub alerts):

- section titles (``=`` ... ``======``, or ``#``) become ``#`` headings, so they cut the chunks
  and make the outline; the document header's author and revision lines are dropped;
- listing, literal, source and fenced blocks become fenced code in their language (``[source,
  java]``, ``:source-language:``); callout lists become numbered lists;
- admonitions (``NOTE:``, ``[WARNING]``, ``====`` blocks) become GitHub alerts; example,
  sidebar and open blocks their content, quote and verse blocks Markdown quotes;
- ``*`` / ``-`` / ``.`` lists (nested by marker), checklists and description lists;
- ``|===`` tables (and CSV ``,===`` / DSV ``:===``) become pipe tables, spanned cells empty;
- inline markup: bold, italic, monospace, highlights, passthroughs, links, ``<<xref>>`` and
  ``xref:`` (a link to a section of the article, or to the other ``.adoc`` file), images
  (``imagesdir``), keyboard, button and menu macros, footnotes; index terms and anchors drop.
"""

import csv
import logging
import posixpath
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Literal

from exactdocs.ingestion.adapters.driven.markdown_writer import (
    code_span,
    dedented,
    escape,
    fence,
    inline_first,
    prefixed,
    slug,
    table_row,
)
from exactdocs.ingestion.constants import (
    ASCIIDOC_SUFFIXES,
    MAX_INCLUDE_DEPTH,
    MAX_MARKUP_REASON,
)
from exactdocs.ingestion.constants._asciidoc import (
    _ADMONITION_PARAGRAPH,
    _ADMONITIONS,
    _ATTRIBUTE_ENTRY,
    _ATTRIBUTE_ITEM,
    _ATTRIBUTE_REFERENCE,
    _BLOCK_ANCHOR,
    _BLOCK_ATTRIBUTES,
    _BLOCK_MACRO,
    _BLOCK_TITLE,
    _BREAK,
    _BUILTIN_ATTRIBUTES,
    _CALLOUT_ITEM,
    _CELL_SPECIFIER,
    _CHECKBOX,
    _COLUMNS,
    _COMPARISONS,
    _CONDITIONAL,
    _CONVERTER_VERSION,
    _CURVED,
    _CURVED_QUOTES,
    _DELIMITER,
    _DESCRIPTION_ITEM,
    _EMPHASIS,
    _ESCAPED_MARK,
    _EVAL,
    _HARD_BREAK,
    _HARD_BREAK_MARK,
    _HEADING,
    _ID_DROP,
    _INCLUDE,
    _INDEX_TERM,
    _INLINE_ANCHOR,
    _INLINE_IMAGE,
    _INLINE_MACRO,
    _LANGUAGE_TOKEN,
    _LINE_RANGE,
    _LIST_ITEM,
    _MARK,
    _MARKED,
    _MAX_ATTRIBUTE_PASSES,
    _MAX_COLUMNS,
    _MAX_CONDITIONALS,
    _MAX_HEADING_LEVEL,
    _MAX_INDENT,
    _MAX_NESTING,
    _MAX_SUBSTITUTED,
    _MONOSPACE,
    _PASSTHROUGH,
    _PLACEHOLDER,
    _PLACEHOLDERS,
    _SHORTHAND,
    _STRONG,
    _SUBSTITUTED,
    _TABLE,
    _TAG_MARKER,
    _URL,
    _VERBATIM,
    _XREF,
    _XREF_MARK,
    _XREF_PLACEHOLDER,
)
from exactdocs.ingestion.constants._markdown_writer import _PARAGRAPH_START, _TRANSITION
from exactdocs.ingestion.models import ConvertedArticle, IncludeRefused
from exactdocs.ingestion.ports.driven import IncludedFiles

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class _Context:
    """What one conversion knows and collects."""

    path: str
    """The article's repository path."""
    files: IncludedFiles
    """Reads the files ``include::`` names."""
    attributes: dict[str, str] = field(default_factory=dict)
    """The attributes defined so far, by name."""
    notes: list[str] = field(default_factory=list)
    """What was not converted (an include that could not be read), in order."""
    budget: int = _MAX_SUBSTITUTED
    """How many more characters attribute references may put in."""

    @property
    def folder(self) -> str:
        """The article's folder ('' at the repository root)."""
        return posixpath.dirname(self.path)

    def substitute(self, text: str) -> str:
        """Replace ``{name}`` references to defined attributes; others stay as written.

        Args:
            text: A line.

        Returns:
            The line, substituted.
        """

        def value(match: re.Match[str]) -> str:
            """The text a reference stands for.

            Args:
                match: The ``_ATTRIBUTE_REFERENCE`` match.

            Returns:
                The attribute's value, or the reference as written.
            """
            if match[1]:  # \{name}: written as is (the backslash goes in the inline pass)
                return match[0]
            found = self.attributes.get(match[2].lower(), _BUILTIN_ATTRIBUTES.get(match[2]))
            if found is None:
                return match[0]
            if len(found) > self.budget:
                self.notes.append(f"attribute references past {_MAX_SUBSTITUTED} characters")
                return match[0]
            self.budget -= len(found)
            return found

        for _ in range(_MAX_ATTRIBUTE_PASSES):
            if "{" not in text:
                break
            replaced = _ATTRIBUTE_REFERENCE.sub(value, text)
            if replaced == text:
                break
            text = replaced
        return text


def _resolve(folder: str, target: str) -> str | None:
    """Resolve a path an article names from a folder of the repository.

    Args:
        folder: The folder it is relative to ('' for the repository root).
        target: The path as written.

    Returns:
        The repository path, or None when it leaves the repository or is not a plain path.
    """
    target = target.strip()
    if not target or "\\" in target or not target.isprintable() or "://" in target:
        return None
    parts = [] if target.startswith("/") else [p for p in folder.split("/") if p]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in {"", "."}:
            parts.append(part)
    if not parts or any(p.lower() == ".git" for p in parts):
        return None
    return "/".join(parts)


def _attribute_list(text: str) -> tuple[list[str], dict[str, str]]:
    """Parse an attribute list: positional values and ``name=value`` pairs (quotes kept out).

    ``#id``, ``.role`` and ``%option`` shorthands of the first value become ``id``, ``role``
    and ``options``.

    Args:
        text: What is inside the brackets.

    Returns:
        The positional values and the named ones (names lowercased).
    """
    positional: list[str] = []
    named: dict[str, str] = {}
    for raw in _ATTRIBUTE_ITEM.findall(text + ","):
        item = raw.strip()
        name, equals, value = item.partition("=")
        if equals and re.fullmatch(r"[\w-]+", name.strip()):
            named[name.strip().lower()] = value.strip().strip("\"'")
            continue
        item = item.strip("\"'")
        if not positional and _SHORTHAND.match(item):
            style, *rest = re.split(r"(?=[#.%])", item)
            for part in rest:
                key = {"#": "id", ".": "role", "%": "options"}[part[0]]
                named[key] = f"{named[key]},{part[1:]}" if key in named else part[1:]
            item = style
        positional.append(item)
    return positional, named


# --- the preprocessor ---


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while reading
class _File:
    """One file the preprocessor reads (the article or an included file)."""

    source: str
    """Its repository path."""
    chain: tuple[str, ...]
    """The files that included it, the article first."""
    verbatim: bool
    """It is inside a listing or literal block of the file including it."""
    pending: Iterator[str]
    """Its lines not read yet."""
    out: list[str] = field(default_factory=list)
    """The lines written so far."""
    active: list[bool] = field(default_factory=list)
    """Whether each open conditional keeps its content."""
    delimiter: str | None = None
    """The delimiter of the verbatim block being read, if any."""
    substitute_block: bool = False
    """The verbatim block being read asked for attribute substitution."""
    wants_substitution: bool = False
    """The block attributes just read ask for attribute substitution."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while reading
class _Preprocessor:
    """Resolves includes, conditionals, attribute entries and comments (module docs)."""

    context: _Context
    """The conversion's context."""
    leveloffset: int = 0
    """Added to the level of every section title (``:leveloffset:``, ``leveloffset=``)."""

    def lines(self, text: str, source: str, chain: tuple[str, ...], *, verbatim: bool) -> list[str]:
        """Preprocess one file's text.

        Args:
            text: The text.
            source: The repository path of the file it is (the article or an included file).
            chain: The files that included it, the article first.
            verbatim: The text is inside a listing or literal block of the file including it:
                only includes and conditionals are read.

        Returns:
            The lines the block parser reads.
        """
        pending = iter(text.splitlines())
        state = _File(source=source, chain=chain, verbatim=verbatim, pending=pending)
        for line in state.pending:
            if not self._directive(state, line) and all(state.active):
                if state.verbatim:
                    state.out.append(line)
                elif state.delimiter is not None:
                    self._verbatim_line(state, line)
                else:
                    self._line(state, line.rstrip())
        return state.out

    def _directive(self, state: _File, line: str) -> bool:
        """Read a conditional or an include (while every open conditional is true).

        Args:
            state: The file being read.
            line: The line.

        Returns:
            True when the line was a directive.
        """
        if (conditional := _CONDITIONAL.match(line)) and not conditional[1]:
            if all(state.active):
                self._conditional(conditional, state.active, state.out)
            elif conditional[2] == "endif":
                state.active.pop()
            elif conditional[2] == "ifeval" or not conditional[4]:
                state.active.append(False)
            return True
        if all(state.active) and (include := _INCLUDE.match(line)) and not include[1]:
            if (state.delimiter or "").startswith("////"):
                return True  # inside a comment block: dropped unread
            inside = state.verbatim or state.delimiter is not None
            state.out.extend(
                self._include(include[2], include[3], state.source, state.chain, verbatim=inside)
            )
            return True
        return False

    def _verbatim_line(self, state: _File, line: str) -> None:
        """Read a line of a listing, literal, passthrough or comment block of this file.

        Args:
            state: The file being read.
            line: The line.
        """
        delimiter = state.delimiter or ""
        comment = delimiter.startswith("////")
        if line.rstrip() == delimiter:
            if not comment:
                state.out.append(line.rstrip())
            state.delimiter = None
        elif not comment:
            state.out.append(self.context.substitute(line) if state.substitute_block else line)

    def _line(self, state: _File, line: str) -> None:
        """Read a line outside verbatim blocks: entries, comments, titles and text.

        Args:
            state: The file being read.
            line: The line, without trailing spaces.
        """
        if _DELIMITER.match(line) and line[0] in _VERBATIM and line != "--":
            state.delimiter = "```" if line.startswith("```") else line
            state.substitute_block, state.wants_substitution = state.wants_substitution, False
            if not line.startswith("////"):
                state.out.append(line)
            return
        if line.startswith("//"):
            return
        if entry := _ATTRIBUTE_ENTRY.match(line):
            value = entry[4] or ""
            while value.endswith((" \\", "\t\\")):
                value = value[:-1].rstrip() + " " + next(state.pending, "").strip()
            self._attribute(entry[2], value, unset=bool(entry[1] or entry[3]), out=state.out)
            return
        if _BLOCK_ATTRIBUTES.match(line):
            state.wants_substitution = bool(_SUBSTITUTED.search(line))
            state.out.append(line)
            return
        if not _BLOCK_TITLE.match(line) and not _BLOCK_ANCHOR.match(line):
            state.wants_substitution = False
        if (heading := _HEADING.match(line)) and self.leveloffset:
            level = max(0, min(_MAX_HEADING_LEVEL - 1, len(heading[1]) - 1 + self.leveloffset))
            line = f"{'=' * (level + 1)} {heading[2]}"
        state.out.append(self.context.substitute(line))

    def _conditional(self, match: re.Match[str], active: list[bool], out: list[str]) -> None:
        """Open, close or apply a conditional while its enclosing ones are true.

        Args:
            match: The ``_CONDITIONAL`` match.
            active: Whether each open conditional keeps its content; changed in place.
            out: The output lines (a one-line conditional's text goes there).
        """
        kind, target, content = match[2], match[3], match[4]
        if kind == "endif":
            if active:
                active.pop()
            return
        keep = self._evaluate(kind, target, content)
        if kind != "ifeval" and content:  # ifdef::name[text]: one line
            if keep:
                out.append(self.context.substitute(content))
            return
        if len(active) < _MAX_CONDITIONALS:
            active.append(keep)

    def _evaluate(self, kind: str, target: str, content: str) -> bool:
        """Tell whether a conditional keeps what it encloses.

        Args:
            kind: ``ifdef``, ``ifndef`` or ``ifeval``.
            target: The attribute names (``a,b``: any; ``a+b``: all).
            content: The ``ifeval`` expression.

        Returns:
            True to keep it.
        """
        defined = self.context.attributes
        if kind == "ifeval":
            return _compare(self.context.substitute(content))
        if "+" in target:
            every = all(n.strip().lower() in defined for n in target.split("+"))
            return every if kind == "ifdef" else not every
        some = any(n.strip().lower() in defined for n in target.split(","))
        return some if kind == "ifdef" else not some

    def _attribute(self, name: str, value: str, *, unset: bool, out: list[str]) -> None:
        """Define or unset an attribute; ``leveloffset`` moves section titles.

        Args:
            name: Its name.
            value: Its value (attributes in it are substituted).
            unset: The entry unsets it.
            out: The output lines: attributes the blocks read are handed on.
        """
        name = name.lower()
        attributes = self.context.attributes
        if unset:
            attributes.pop(name, None)
            value = ""
        else:
            value = self.context.substitute(value)
            attributes[name] = value
        if name == "leveloffset":
            number = re.fullmatch(r"\s*([+-]?)(\d+)\s*", value)
            if number is None:
                self.leveloffset = 0
            elif number[1]:
                self.leveloffset += int(number[2]) * (-1 if number[1] == "-" else 1)
            else:
                self.leveloffset = int(number[2])
        elif name in {"imagesdir", "source-language"}:
            out.append(f"{_MARK}{name}={value}")

    def _include(
        self, target: str, options: str, source: str, chain: tuple[str, ...], *, verbatim: bool
    ) -> list[str]:
        """Read the lines an ``include::`` names, preprocessed; or say why they are missing.

        Args:
            target: The path as written.
            options: The attribute list (``lines``, ``tags``, ``leveloffset``...).
            source: The file the directive is in.
            chain: The files that included that one, the article first.
            verbatim: The directive is inside a listing or literal block.

        Returns:
            The lines.
        """
        target = self.context.substitute(target.strip())
        _, named = _attribute_list(options)
        optional = "optional" in f"{named.get('opts', '')},{named.get('options', '')}"
        path = _resolve(posixpath.dirname(source), target)
        chain = (*chain, source)
        refused = (
            "not a path inside the repository"
            if path is None
            else "it includes itself"
            if path in chain
            else f"more than {MAX_INCLUDE_DEPTH} levels deep"
            if len(chain) > MAX_INCLUDE_DEPTH
            else None
        )
        text: str | None = None
        if refused is None and path is not None:
            found = self.context.files.read(path)
            if isinstance(found, IncludeRefused):
                refused = found.reason
            else:
                text = found
        if text is None:
            if optional:
                return []
            self.context.notes.append(f"include {path or target}: {refused}")
            said = f"Not included: {target} ({refused})."
            return [said] if verbatim else ["", said, ""]
        lines = _selected(text.splitlines(), named)
        if (indent := named.get("indent", "")).isascii() and indent.isdigit():
            spaces = " " * min(int(indent), _MAX_INDENT)
            lines = [spaces + x if x.strip() else x for x in dedented(lines)]
        saved = self.leveloffset
        if offset := re.fullmatch(r"\s*([+-]?)(\d+)\s*", named.get("leveloffset", "")):
            number = int(offset[2]) * (-1 if offset[1] == "-" else 1)
            self.leveloffset = saved + number if offset[1] else number
        try:
            return self.lines("\n".join(lines), path or target, chain, verbatim=verbatim)
        finally:
            self.leveloffset = saved


def _compare(expression: str) -> bool:
    """Evaluate an ``ifeval`` comparison: numbers as numbers, anything else as text.

    Args:
        expression: ``a == b`` (attributes already substituted).

    Returns:
        Its truth; False when it is not a comparison.
    """
    match = _EVAL.match(expression)
    if match is None:
        return False
    left, compare, right = match[1].strip("\"'"), _COMPARISONS[match[2]], match[3].strip("\"'")
    try:
        return compare(float(left), float(right))
    except ValueError:
        return compare(left, right)


def _selected(lines: list[str], options: dict[str, str]) -> list[str]:
    """Keep the lines an include's ``lines`` or ``tag``/``tags`` option selects.

    Tag markers (``tag::name[]``, ``end::name[]``) are always left out.

    Args:
        lines: The included file's lines.
        options: The include's named options.

    Returns:
        The lines kept.
    """
    if spec := options.get("lines"):
        kept: list[str] = []
        for part in re.split(r"[;,]", spec):
            if (found := _LINE_RANGE.match(part)) is not None:
                first = int(found[1])
                last = first if found[2] is None else int(found[2] or -1)
                kept.extend(lines[max(first, 1) - 1 : len(lines) if last < 0 else last])
        return kept
    names = [n.strip() for n in re.split(r"[;,]", options.get("tags", options.get("tag", "")))]
    return _tagged(lines, [n for n in names if n])


def _tagged(lines: list[str], names: list[str]) -> list[str]:
    """Keep the lines of the tagged regions named (``x``, ``!x``, ``*``, ``**``).

    Args:
        lines: The included file's lines.
        names: The tags asked for (none: every line).

    Returns:
        The lines kept, without the tag markers.
    """
    positive = [n for n in names if not n.startswith("!")]
    wanted = {n for n in positive if n not in {"*", "**"}}
    unwanted = {n[1:] for n in names if n.startswith("!")}
    untagged = not positive or "**" in positive  # only exclusions: they start from ``**``
    tagged = "*" not in unwanted and (not positive or "*" in positive or "**" in positive)
    kept: list[str] = []
    open_tags: list[str] = []
    for line in lines:
        if marker := _TAG_MARKER.search(line):
            if marker[1] == "tag":
                open_tags.append(marker[2])
            elif marker[2] in open_tags:
                open_tags.remove(marker[2])
            continue
        decided = next(
            (tag not in unwanted for tag in reversed(open_tags) if tag in wanted | unwanted), None
        )
        if decided is None:
            decided = tagged if open_tags else untagged
        if decided:
            kept.append(line)
    return kept


# --- the block parser ---


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class _Pending:
    """What the lines before a block said about it: its attributes, ID and title."""

    positional: list[str] = field(default_factory=list)
    """The attribute list's positional values (the style first)."""
    named: dict[str, str] = field(default_factory=dict)
    """Its named values."""
    anchor: str | None = None
    """The block's ID."""
    title: str | None = None
    """The block's title (``.Title``)."""

    @property
    def style(self) -> str:
        """The block's style: the first positional value ('' for none)."""
        return self.positional[0] if self.positional else ""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class _Item:
    """One list item while its list is read."""

    marker: str
    """Its marker, normalised (``*``, ``**``, ``.``, ``1.``, ``::``, ``<>``...)."""
    text: list[str] = field(default_factory=list)
    """Its text lines (for a description item, the definition)."""
    term: str | None = None
    """A description item's term."""
    checked: bool | None = None
    """A checklist item's box."""
    blocks: list[str] = field(default_factory=list)
    """Blocks attached with ``+``, as Markdown."""
    children: list[_Item] = field(default_factory=list)
    """The items of the list nested in it."""


class _Writer:
    """Writes the preprocessed lines as Markdown blocks (module docs)."""

    def __init__(self, context: _Context) -> None:
        """Start writing an article.

        Args:
            context: The conversion's context.
        """
        self._context = context
        self._pieces: list[str] = []
        self._xrefs: list[tuple[str, str | None]] = []
        self._anchors: dict[str, str] = {}
        self._titles: dict[str, str] = {}
        self._used: set[str] = set()
        self._imagesdir = ""
        self._language = ""
        self._first = True

    def write(self, lines: list[str]) -> str:
        """Write the article.

        Args:
            lines: The preprocessed lines.

        Returns:
            The Markdown body.
        """
        body = "\n\n".join(b for b in self._blocks(lines, 0) if b.strip())
        return _XREF_MARK.sub(lambda m: self._xref(*self._xrefs[int(m[1])]), body) + "\n"

    # --- blocks ---

    def _blocks(self, lines: list[str], depth: int) -> list[str]:
        """Write a sequence of blocks.

        Args:
            lines: The lines.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks, as Markdown.
        """
        if depth > _MAX_NESTING:
            self._context.notes.append(f"blocks nested more than {_MAX_NESTING} deep, kept as text")
            return [fence("\n".join(lines), "asciidoc")]
        blocks: list[str] = []
        pending = _Pending()
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            if line.startswith(_MARK):
                self._mark(line)
                i += 1
                continue
            if not line.strip():
                i += 1
                continue
            if (found := _BLOCK_ANCHOR.match(line)) is not None:
                pending.anchor = found[1]
                i += 1
                continue
            if _BLOCK_ATTRIBUTES.match(line) and not _DELIMITER.match(line):
                positional, named = _attribute_list(line[1:-1])
                pending.positional, pending.named = positional or pending.positional, named
                pending.anchor = named.get("id", pending.anchor)
                i += 1
                continue
            if (found := _BLOCK_TITLE.match(line)) is not None and not line.startswith(".."):
                pending.title = found[1]
                i += 1
                continue
            written, i = self._block(lines, i, pending, depth)
            blocks.extend(written)
            self._first = False
            pending = _Pending()
        return blocks

    def _block(
        self, lines: list[str], i: int, pending: _Pending, depth: int
    ) -> tuple[list[str], int]:
        """Write the block that starts at line ``i``.

        Args:
            lines: The lines.
            i: Where the block starts.
            pending: What the lines before it said about it.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The block's Markdown and the line after it.
        """
        line = lines[i].rstrip()
        if (heading := _HEADING.match(line)) is not None:
            return self._heading(lines, i, heading, pending)
        if _BREAK.match(line):
            return ([] if line.startswith("<") else [_TRANSITION]), i + 1
        if (macro := _BLOCK_MACRO.match(line)) is not None:
            return self._macro(macro, pending), i + 1
        if _DELIMITER.match(line):
            end = next((j for j in range(i + 1, len(lines)) if self._closes(lines[j], line)), None)
            inner = lines[i + 1 : end]
            info = line[3:].strip() if line.startswith("```") else ""
            return self._delimited(line, info, inner, pending, depth), len(
                lines
            ) if end is None else end + 1
        if _LIST_ITEM.match(line) or _CALLOUT_ITEM.match(line) or self._is_term(line):
            return self._list(lines, i, depth)
        end = i + 1
        while end < len(lines) and lines[end].strip() and not self._interrupts(lines[end]):
            end += 1
        paragraph = lines[i:end]
        return self._paragraph(paragraph, pending, depth), end

    def _mark(self, line: str) -> None:
        """Take an attribute the preprocessor handed on.

        Args:
            line: The marked line (``name=value``).
        """
        name, _, value = line[len(_MARK) :].partition("=")
        if name == "imagesdir":
            self._imagesdir = value
        elif name == "source-language":
            self._language = value

    @staticmethod
    def _closes(line: str, opening: str) -> bool:
        """Tell whether a line closes the delimited block an opening line started.

        Args:
            line: The line.
            opening: The opening delimiter.

        Returns:
            True when it closes it.
        """
        line = line.rstrip()
        if opening.startswith("```"):
            return line == "```"
        return line == opening

    @staticmethod
    def _is_term(line: str) -> bool:
        """Tell whether a line starts a description list item (and is not a macro or URL).

        Args:
            line: The line.

        Returns:
            True for ``term:: definition``.
        """
        found = _DESCRIPTION_ITEM.match(line)
        return bool(found) and not re.match(r"^\s*[\w-]+::\S", line) and "://" not in line

    @staticmethod
    def _interrupts(line: str) -> bool:
        """Tell whether a line ends the paragraph before it.

        Args:
            line: The line.

        Returns:
            True for a delimiter, block attributes or an anchor, or a marked line.
        """
        stripped = line.rstrip()
        return bool(
            stripped.startswith(_MARK)
            or (_DELIMITER.match(stripped) and stripped != "--")
            or _BLOCK_ANCHOR.match(stripped)
            or (_BLOCK_ATTRIBUTES.match(stripped) and not stripped.startswith("[["))
        )

    def _heading(
        self, lines: list[str], i: int, heading: re.Match[str], pending: _Pending
    ) -> tuple[list[str], int]:
        """Write a section title as a heading; after the document title, skip the header.

        Args:
            lines: The lines.
            i: Where the title is.
            heading: Its ``_HEADING`` match.
            pending: What the lines before it said (its ID).

        Returns:
            The heading and the line after it (and after the header's author and revision).
        """
        level = len(heading[1])
        text = self._inline(heading[2])
        plain = _plain(text)
        anchor = slug(plain, self._used)
        ids = {pending.anchor or "", "_" + _ID_DROP.sub("_", plain.lower()).strip("_")}
        for found in ids - {""}:
            self._anchors.setdefault(found, anchor)
            self._titles.setdefault(found, plain)
        end = i + 1
        if level == 1 and self._first:  # the author and revision lines of the header
            while end < len(lines) and end < i + 3 and lines[end].strip():
                if lines[end].startswith(_MARK):
                    self._mark(lines[end])
                end += 1
        return [f"{'#' * min(level, _MAX_HEADING_LEVEL)} {text}".rstrip()], end

    def _macro(self, macro: re.Match[str], pending: _Pending) -> list[str]:
        """Write a block macro: an image, a link to a video or audio file; a ``toc`` is dropped.

        Args:
            macro: The ``_BLOCK_MACRO`` match.
            pending: What the lines before it said (its title).

        Returns:
            The blocks.
        """
        kind, target, attributes = macro[1], macro[2], macro[3]
        caption = [f"**{self._inline(pending.title)}**"] if pending.title else []
        if kind == "toc":
            return []
        if kind == "image":
            return [*caption, self._image(target, attributes)]
        link = self._context.substitute(target)
        return [*caption, f"[{escape(link)}]({_target(link)})"]

    def _delimited(
        self, line: str, info: str, inner: list[str], pending: _Pending, depth: int
    ) -> list[str]:
        """Write a delimited block by its kind and style.

        Args:
            line: The opening delimiter.
            info: A fenced block's info string.
            inner: The lines between the delimiters.
            pending: What the lines before it said.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks.
        """
        style = pending.style.lower()
        title = [f"**{self._inline(pending.title)}**"] if pending.title else []
        kind = line[0]
        code = "\n".join(inner)
        if line.startswith("```") or (kind in {"-", "."} and line != "--"):
            blocks = [fence(code, info or self._code_language(pending))]
        elif kind == "+":
            math = style in {"stem", "latexmath", "asciimath"}
            blocks = [fence(code, "math" if math else "html")]
        elif _TABLE.match(line):
            blocks = self._table(kind, inner, pending, depth)
        elif line == "--" and style in {"source", "listing", "literal"}:
            blocks = [fence(code, self._code_language(pending))]
        elif style.upper() in _ADMONITIONS:
            return self._alert(style.upper(), self._blocks(inner, depth + 1), pending)
        elif kind == "_" or (style in {"quote", "verse"} and line == "--"):
            blocks = self._quote(inner, pending, depth)
        else:  # example, sidebar, open block; comments say nothing
            commented = kind == "/" or style == "comment"
            blocks = [] if commented else self._blocks(inner, depth + 1)
        return [*title, *blocks] if blocks else []

    def _code_language(self, pending: _Pending) -> str:
        """The language of a code block: ``[source,java]``, ``language=``, ``:source-language:``.

        Args:
            pending: The block's attributes.

        Returns:
            The language ('' for none).
        """
        style = pending.style.lower()
        language = pending.named.get("language", "")
        if not language and style in {"source", ""} and len(pending.positional) > 1:
            language = pending.positional[1]
        if not language and style == "source":
            language = self._language
        language = language.strip().lower()
        return language if _LANGUAGE_TOKEN.match(language) else ""

    def _alert(self, kind: str, body: list[str], pending: _Pending) -> list[str]:
        """Write an admonition as a GitHub alert, its title (if any) in bold first.

        Args:
            kind: ``NOTE``, ``TIP``, ``IMPORTANT``, ``WARNING`` or ``CAUTION``.
            body: Its blocks, as Markdown.
            pending: Its attributes (title).

        Returns:
            The block.
        """
        if pending.title:
            body = inline_first(body, f"**{self._inline(pending.title)}**")
        alert = "\n".join([f"[!{_ADMONITIONS[kind]}]", "\n\n".join(body)]).rstrip()
        return [prefixed(alert, "> ", "> ")]

    def _quote(self, inner: list[str], pending: _Pending, depth: int) -> list[str]:
        """Write a quote or verse block as a Markdown quote, with its attribution.

        Args:
            inner: Its lines.
            pending: Its attributes (``[quote, author, source]``).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The block.
        """
        if pending.style.lower() == "verse":
            text = "\\\n".join(self._inline(x) for x in inner if x.strip())
            body = [text] if text else []
        else:
            body = self._blocks(inner, depth + 1)
        cited = ", ".join(self._inline(p) for p in pending.positional[1:3] if p)
        if cited:
            body.append(f"— {cited}")
        return [prefixed("\n\n".join(body), "> ", "> ")] if body else []

    def _paragraph(self, lines: list[str], pending: _Pending, depth: int) -> list[str]:
        """Write a paragraph by its style: text, an admonition, code, a quote.

        Args:
            lines: Its lines.
            pending: What the lines before it said.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks.
        """
        title = [f"**{self._inline(pending.title)}**"] if pending.title else []
        style = pending.style.lower()
        indented = lines[0][:1] in {" ", "\t"}
        admonition = _ADMONITION_PARAGRAPH.match(lines[0])
        if (indented and style != "normal") or style in {"source", "listing", "literal", "pass"}:
            code = dedented(lines) if indented else lines
            language = "html" if style == "pass" else self._code_language(pending)
            blocks = [fence("\n".join(code), language)]
        elif style.upper() in _ADMONITIONS or admonition is not None:
            kind, text = (
                (admonition[1], [admonition[2], *lines[1:]]) if admonition else (style, lines)
            )
            return self._alert(kind.upper(), [self._text(text)], pending)
        elif style in {"quote", "verse"}:
            blocks = self._quote(lines, pending, depth)
        else:
            blocks = [] if style == "comment" else [self._text(lines)]
        return [*title, *blocks] if blocks else []

    def _text(self, lines: Sequence[str]) -> str:
        """Write a paragraph's lines as one Markdown paragraph (hard breaks kept).

        Args:
            lines: Its lines.

        Returns:
            The paragraph.
        """
        parts = [
            self._inline(_HARD_BREAK.sub("", x))
            + (_HARD_BREAK_MARK if _HARD_BREAK.search(x) else "")
            for x in lines
        ]
        text = " ".join(p.strip() for p in parts).strip().rstrip(_HARD_BREAK_MARK)
        text = text.replace(_HARD_BREAK_MARK + " ", "\\\n").replace(_HARD_BREAK_MARK, "")
        return "\n".join(f"\\{x}" if _PARAGRAPH_START.match(x) else x for x in text.split("\n"))

    # --- lists ---

    def _list(self, lines: list[str], i: int, depth: int) -> tuple[list[str], int]:
        """Write the list that starts at line ``i``, nested by marker.

        Args:
            lines: The lines.
            i: Where its first item is.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The list and the line after it.
        """
        root = _Item(marker="")
        stack: list[_Item] = []
        while i < len(lines):
            line = lines[i].rstrip()
            item = self._item(line)
            if item is not None and stack and (item.marker == "<>") != (stack[0].marker == "<>"):
                break  # a callout list never mixes with another list
            if item is not None:
                _place(item, stack, root)
                i += 1
                continue
            if not stack:
                break
            current = stack[-1]
            if line == "+":
                start = i + 1
                end = self._attached(lines, start)
                current.blocks.extend(self._blocks(lines[start:end], depth + 1))
                i = end
                continue
            if not line.strip():
                after = next((j for j in range(i, len(lines)) if lines[j].strip()), len(lines))
                following = self._item(lines[after].rstrip()) if after < len(lines) else None
                if following is None or following.marker not in {s.marker for s in stack}:
                    break  # after a blank line only a sibling of an open item goes on
                i = after
                continue
            if self._interrupts(line) or (_BLOCK_TITLE.match(line) and not current.text):
                break
            current.text.append(line.strip())
            i += 1
        return [self._items(root.children, depth)], i

    def _item(self, line: str) -> _Item | None:
        """Read a list item's first line.

        Args:
            line: The line.

        Returns:
            The item, or None when the line starts none.
        """
        if (found := _LIST_ITEM.match(line)) is not None:
            marker = "1." if found[1][0].isdigit() else found[1]
            text = found[2]
            checked: bool | None = None
            if marker[0] in {"*", "-"} and (box := _CHECKBOX.match(text)):
                checked, text = box[1] != " ", text[box.end() :]
            return _Item(marker=marker, text=[text], checked=checked)
        if (found := _CALLOUT_ITEM.match(line)) is not None:
            return _Item(marker="<>", text=[found[2]])
        if self._is_term(line) and (found := _DESCRIPTION_ITEM.match(line)) is not None:
            return _Item(marker=found[2], term=found[1].strip(), text=[found[3] or ""])
        return None

    def _attached(self, lines: list[str], start: int) -> int:
        """Find the end of the block a ``+`` attaches to a list item.

        Args:
            lines: The lines.
            start: The line after the ``+``.

        Returns:
            The line after the block.
        """
        i = start
        while i < len(lines) and (
            _BLOCK_ATTRIBUTES.match(lines[i].rstrip())
            or _BLOCK_TITLE.match(lines[i].rstrip())
            or _BLOCK_ANCHOR.match(lines[i].rstrip())
        ):
            i += 1
        if i < len(lines) and _DELIMITER.match(opening := lines[i].rstrip()):
            end = next(
                (j for j in range(i + 1, len(lines)) if self._closes(lines[j], opening)), None
            )
            return len(lines) if end is None else end + 1
        while i < len(lines) and lines[i].strip() and lines[i].rstrip() != "+":
            if self._item(lines[i].rstrip()) is not None:
                break
            i += 1
        return i

    def _items(self, items: list[_Item], depth: int) -> str:
        """Write sibling list items as a Markdown list.

        Args:
            items: The items.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The list.
        """
        written: list[str] = []
        for n, item in enumerate(items, 1):
            ordered = item.marker[0] in {".", "1", "<"}
            marker = f"{n}. " if ordered else "- "
            text = self._text([x for x in item.text if x]) if any(item.text) else ""
            if item.term is not None:
                term = f"**{self._inline(item.term)}**"
                text = f"{term}: {text}" if text else term
            if item.checked is not None:
                text = f"[{'x' if item.checked else ' '}] {text}"
            parts = [text, *item.blocks]
            if item.children:
                parts.append(self._items(item.children, depth + 1))
            kept = [p for p in parts if p]
            content = "\n\n".join(kept) if item.blocks else "\n".join(kept)
            written.append(prefixed(content.strip("\n"), marker, " " * len(marker)))
        return ("\n\n" if any(item.blocks for item in items) else "\n").join(written)

    # --- tables ---

    def _table(self, kind: str, inner: list[str], pending: _Pending, depth: int) -> list[str]:
        """Write a table as a pipe table; spanned cells are left empty.

        The first row is the header when the table names none (a pipe table needs one).

        Args:
            kind: The delimiter's first character: ``|`` or ``!`` (cells), ``,`` (CSV),
                ``:`` (DSV).
            inner: The lines between the delimiters.
            pending: The table's attributes (``cols``, ``options``, ``format``, ``separator``).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The table.
        """
        named = pending.named
        form = named.get("format", {",": "csv", ":": "dsv"}.get(kind, "psv"))
        separator = named.get("separator", {"csv": ",", "dsv": ":", "tsv": "\t"}.get(form, kind))
        first = next((n for n, x in enumerate(inner) if x.strip()), None)
        if first is None:
            return []
        rows: list[list[str]] = []
        if form in {"csv", "tsv", "dsv"}:
            rows = self._delimited_rows(inner, form, separator)
            width = max((len(r) for r in rows), default=0)
        else:
            width = _width(named.get("cols", "")) or len(
                self._cells(inner[first], separator, depth)
            )
        if width > _MAX_COLUMNS:
            self._context.notes.append(f"table wider than {_MAX_COLUMNS} columns, kept as text")
            return [fence("\n".join(inner), "asciidoc")]
        if form in {"csv", "tsv", "dsv"}:
            grid = [[*r, *[""] * (width - len(r))] for r in rows]
        else:
            grid = _grid(self._cells("\n".join(inner[first:]), separator, depth), width or 1)
        if not grid:
            return []
        width = len(grid[0])
        lines = [table_row(grid[0]), table_row(["---"] * width), *(table_row(r) for r in grid[1:])]
        return ["\n".join(lines)]

    def _delimited_rows(self, inner: list[str], form: str, separator: str) -> list[list[str]]:
        """Read the rows of a CSV, TSV or DSV table.

        Args:
            inner: The lines between the delimiters.
            form: ``csv``, ``tsv`` or ``dsv``.
            separator: The cell separator.

        Returns:
            The rows' cells, as Markdown.
        """
        text = [x for x in inner if x.strip()]
        if form == "dsv":
            rows = [re.split(rf"(?<!\\){re.escape(separator)}", x) for x in text]
        else:
            rows = list(csv.reader(text, delimiter=separator[:1] or ","))
        return [[self._inline(c.strip()).replace("|", "\\|") for c in r] for r in rows]

    def _cells(self, text: str, separator: str, depth: int) -> list[tuple[str, int, int]]:
        """Read a table's cells, with their spans.

        Args:
            text: The table's content.
            separator: The cell separator (``|``, or ``!`` in a nested table).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            Each cell's Markdown, columns spanned and rows spanned.
        """
        parts = re.split(rf"(?<!\\){re.escape(separator)}", text)
        cells: list[tuple[str, int, int]] = []
        specifier: re.Match[str] | None = None
        for n, part in enumerate(parts):
            following = _CELL_SPECIFIER.search(part) if n < len(parts) - 1 else None
            body = part[: following.start()] if following and following[0] else part
            if n > 0:
                style = specifier[0][-1:] if specifier and specifier[0] else ""
                written = self._cell(body, style, depth)
                repeat = min(int(specifier[1]), _MAX_COLUMNS) if specifier and specifier[1] else 1
                across = int(specifier[2]) if specifier and specifier[2] else 1
                down = int(specifier[3]) if specifier and specifier[3] else 1
                cells.extend([(written, across, down)] * repeat)
            specifier = following
        return cells

    def _cell(self, text: str, style: str, depth: int) -> str:
        """Write a table cell on one line.

        Args:
            text: Its text.
            style: Its style (``a``: AsciiDoc blocks; ``l``, ``m``: literal; others: text).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            Its Markdown, with ``|`` escaped.
        """
        text = text.replace(r"\|", "|").strip()
        if style == "a":
            blocks = self._blocks(text.split("\n"), depth + 1)
            written = " ".join(b.replace("\n", " ") for b in blocks)
        elif style in {"l", "m"}:
            written = code_span(text)
        else:
            paragraphs = re.split(r"\n\s*\n", text)
            written = " ".join(self._text(p.split("\n")).replace("\n", " ") for p in paragraphs)
        return written.replace("|", "\\|")

    # --- inline markup ---

    def _inline(self, text: str) -> str:
        """Write inline AsciiDoc as Markdown on one line.

        Args:
            text: The text.

        Returns:
            The Markdown.
        """
        stash = self._stash
        text = _CURVED_QUOTES.sub(lambda m: _CURVED[m[1]].format(m[2]), text)
        text = _MONOSPACE.sub(lambda m: stash(code_span(_unplussed(m[1] or m[2]))), text)
        text = _PASSTHROUGH.sub(lambda m: stash(escape(m[1] or m[2] or m[3] or "")), text)
        text = _ESCAPED_MARK.sub(lambda m: stash(escape(m[1])), text)
        text = _INLINE_ANCHOR.sub("", text)
        text = _INDEX_TERM.sub(lambda m: m[1] or "", text)
        text = _INLINE_IMAGE.sub(lambda m: stash(self._image(m[1], m[2])), text)
        text = _XREF.sub(self._xref_mark, text)
        text = _URL.sub(self._link, text)
        text = _INLINE_MACRO.sub(self._inline_macro, text)
        text = _STRONG.sub(lambda m: stash(_strong(self._inline(m[1] or m[2]), "**")), text)
        text = _EMPHASIS.sub(lambda m: stash(_strong(self._inline(m[1] or m[2]), "*")), text)
        text = _MARKED.sub(lambda m: stash(self._inline(m[1] or m[2])), text)
        written = escape(text)
        for _ in range(len(self._pieces) + 1):
            if "\x00" not in written:
                break
            written = _PLACEHOLDERS.sub(lambda m: self._pieces[int(m[1])], written)
        return written.strip()

    def _stash(self, markdown: str) -> str:
        """Keep a piece already written as Markdown out of the rest of the inline pass.

        Args:
            markdown: The piece.

        Returns:
            Its placeholder.
        """
        self._pieces.append(markdown)
        return _PLACEHOLDER.format(len(self._pieces) - 1)

    def _xref_mark(self, match: re.Match[str]) -> str:
        """Hold a cross reference until every section's anchor is known.

        Args:
            match: The ``_XREF`` match.

        Returns:
            Its placeholder.
        """
        target = (match[1] or match[3] or "").strip()
        text = match[2] if match[1] is not None else match[4]
        self._xrefs.append((target, text or None))
        return self._stash(_XREF_PLACEHOLDER.format(len(self._xrefs) - 1))

    def _xref(self, target: str, text: str | None) -> str:
        """Write a cross reference: to a section of this article, or to another file.

        Args:
            target: ``id``, ``file.adoc``, ``file.adoc#id`` or ``file#id``.
            text: Its text, if it has one.

        Returns:
            The Markdown.
        """
        name, hashed, fragment = target.partition("#")
        if not hashed and not name.lower().endswith(ASCIIDOC_SUFFIXES):
            fragment, name = name, ""
        if not name:
            shown = self._inline(text) if text else escape(self._titles.get(fragment, fragment))
            anchor = self._anchors.get(fragment)
            return f"[{shown}](#{anchor})" if anchor else shown
        if not name.lower().endswith(ASCIIDOC_SUFFIXES):
            name += ASCIIDOC_SUFFIXES[0]
        path = _resolve(self._context.folder, name)
        shown = self._inline(text) if text else escape(fragment or posixpath.basename(name))
        if path is None:
            return shown
        return f"[{shown}]({_target(posixpath.relpath(path, self._context.folder or '.'))})"

    def _link(self, match: re.Match[str]) -> str:
        """Write a link: ``link:target[text]`` or a URL, with or without text.

        Args:
            match: The ``_URL`` match.

        Returns:
            A placeholder for the Markdown.
        """
        target = match[1] or match[2]
        text = match[3]
        if text is None and match[2] is None:  # link: needs its brackets
            return match[0]
        if text is None:
            trail = re.search(r"[.,;:!?)]+$", target)
            cut = trail[0] if trail else ""
            target = target[: len(target) - len(cut)]
            return self._stash(f"<{target}>" if " " not in target else escape(target)) + cut
        positional, _ = _attribute_list(text) if "=" in text else ([text], {})
        shown = (positional[0] if positional else "").rstrip("^")
        shown = self._inline(shown) if shown else escape(target.removeprefix("mailto:"))
        return self._stash(f"[{shown}]({_target(target)})")

    def _inline_macro(self, match: re.Match[str]) -> str:
        """Write a keyboard, button, menu or footnote macro; drop anchors and index terms.

        Args:
            match: The ``_INLINE_MACRO`` match.

        Returns:
            A placeholder for the Markdown ('' for what is not shown).
        """
        kind, target, content = match[1], match[2], match[3]
        if kind in {"kbd", "stem", "latexmath", "asciimath"}:
            written = code_span(content)
        elif kind in {"btn", "menu"}:
            items = [target, *(x.strip() for x in re.split(r"\s*>\s*", content) if x.strip())]
            written = f"**{escape(' > '.join(i for i in items if i))}**"
        elif kind in {"footnote", "footnoteref"}:
            note = content.split(",", 1)[-1] if kind == "footnoteref" else content
            written = f" ({self._inline(note)})" if note.strip() else ""
        else:  # anchors and hidden index terms show nothing; indexterm2 its term
            written = escape(content) if kind == "indexterm2" else ""
        return self._stash(written) if written else ""

    def _image(self, target: str, attributes: str) -> str:
        """Write an image, its path relative to the article (``imagesdir`` first).

        Args:
            target: The image's path or URL.
            attributes: Its attribute list (the alt text first).

        Returns:
            The Markdown image.
        """
        target = self._context.substitute(target.strip())
        positional, named = _attribute_list(attributes)
        alt = named.get("alt") or (positional[0] if positional else "")
        if not alt:
            alt = re.sub(r"[-_]+", " ", posixpath.splitext(posixpath.basename(target))[0])
        uri = target
        if "://" not in target and not target.startswith(("data:", "/")):
            base = self._context.substitute(self._imagesdir)
            if "://" in base:
                uri = f"{base.rstrip('/')}/{target}"
            else:
                folder = self._context.folder
                path = _resolve(folder, posixpath.join(base, target) if base else target)
                uri = posixpath.relpath(path, folder or ".") if path else target
        return f"![{escape(alt)}]({_target(uri)})"


def _place(item: _Item, stack: list[_Item], root: _Item) -> None:
    """Put a list item in its list: a sibling of the open item with its marker, else nested.

    Args:
        item: The new item.
        stack: The open items, outermost first; changed in place.
        root: Holds the top-level items.
    """
    while stack and item.marker in {s.marker for s in stack}:
        if stack.pop().marker == item.marker:
            break
    (stack[-1] if stack else root).children.append(item)
    stack.append(item)


def _target(uri: str) -> str:
    """Write a link target Markdown reads whole.

    Args:
        uri: The target.

    Returns:
        It, in angle brackets when it has spaces, parentheses or angle brackets.
    """
    return f"<{uri}>" if re.search(r"[\s()<>]", uri) else uri


def _unplussed(text: str) -> str:
    """The text of monospace written ``+literal+`` (its markup is not read).

    Args:
        text: The monospace text.

    Returns:
        It, without the plus signs.
    """
    if len(text) > 1 and text.startswith("+") and text.endswith("+"):
        return text[1:-1]
    return text


def _strong(text: str, marker: Literal["*", "**"]) -> str:
    """Wrap Markdown in emphasis markers (spaces at its ends stay outside).

    Args:
        text: The content, as Markdown.
        marker: ``*`` or ``**``.

    Returns:
        The emphasis, or the text when it is blank.
    """
    stripped = text.strip()
    return f"{marker}{stripped}{marker}" if stripped else text


def _plain(markdown: str) -> str:
    """The text a heading shows, as markdown-it reads it back (for its anchor).

    Args:
        markdown: The heading's Markdown.

    Returns:
        The text.
    """
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"\\(.)", r"\1", re.sub(r"(?<!\\)[*`]", "", text))
    return text.strip()


def _width(columns: str) -> int:
    """How many columns a ``cols`` attribute names (``3*`` counts three).

    Args:
        columns: The attribute.

    Returns:
        The count (0 when it names none).
    """
    if not columns.strip():
        return 0
    if columns.strip().isdecimal():
        return int(columns.strip())
    count = 0
    for entry in re.split(r"[,;]", columns):
        found = _COLUMNS.match(entry)
        count += int(found[1]) if found and found[1] else 1
    return count


def _grid(cells: Sequence[tuple[str, int, int]], width: int) -> list[list[str]]:
    """Lay cells out on rows of ``width`` columns, honouring their spans.

    Args:
        cells: Each cell's Markdown, columns spanned and rows spanned.
        width: How many columns the table has.

    Returns:
        The rows.
    """
    grid: list[list[str]] = []
    spanned: set[tuple[int, int]] = set()
    row = column = 0
    for text, across, down in cells:
        while (row, column) in spanned or column >= width:
            row, column = (row + 1, 0) if column + 1 >= width else (row, column + 1)
        while len(grid) <= row:
            grid.append([""] * width)
        grid[row][column] = text
        wide, tall = min(across, width - column), min(down, len(cells))  # the rest is outside
        spanned |= {(row + r, column + c) for r in range(tall) for c in range(wide)}
    return grid


class AsciiDocConverter:
    """The ``MarkupConverter`` for AsciiDoc: Markdown out, nothing run (module docs)."""

    @property
    def version(self) -> str:
        """The converter's version (its own parser decides the output)."""
        return f"asciidoc {_CONVERTER_VERSION}"

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes it converts: ``.adoc``, ``.asciidoc``."""
        return ASCIIDOC_SUFFIXES

    def convert(self, path: str, source: str, files: IncludedFiles) -> ConvertedArticle:
        """Convert one AsciiDoc file; see the ``MarkupConverter`` port.

        Never raises for what the file holds: a file the parser fails on is kept verbatim as a
        code block, with a problem.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files its includes name.

        Returns:
            The Markdown body and the problems.
        """
        context = _Context(path=path, files=files)
        try:
            lines = _Preprocessor(context=context).lines(source, path, (), verbatim=False)
            body = _Writer(context).write(lines)
        except Exception:
            logger.warning("could not convert %s from AsciiDoc", path, exc_info=True)
            return ConvertedArticle(
                body=fence(source, "asciidoc") + "\n",
                problems=("not valid AsciiDoc; imported as plain text",),
            )
        return ConvertedArticle(body=body, problems=_problems(context))


def _problems(context: _Context) -> tuple[str, ...]:
    """Say what of the file was not converted, in one line.

    Args:
        context: The conversion's context.

    Returns:
        One problem, or none.
    """
    said = list(dict.fromkeys(context.notes))
    if not said:
        return ()
    text = "AsciiDoc: " + "; ".join(said)
    if len(text) > MAX_MARKUP_REASON:
        text = text[: MAX_MARKUP_REASON - 1] + "…"
    return (text,)
