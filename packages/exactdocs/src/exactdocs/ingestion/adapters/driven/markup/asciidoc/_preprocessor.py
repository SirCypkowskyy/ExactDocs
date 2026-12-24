"""The first pass, line by line: includes, conditionals, attribute entries and comments."""

import posixpath
import re
from dataclasses import dataclass
from typing import Literal

from exactdocs.ingestion.adapters.driven.markup._includes import include_path, repository_path
from exactdocs.ingestion.adapters.driven.markup.asciidoc._attributes import attribute_list
from exactdocs.ingestion.adapters.driven.markup.asciidoc._context import Context
from exactdocs.ingestion.adapters.driven.markup.asciidoc._directives import compare, selected
from exactdocs.ingestion.adapters.driven.markup.asciidoc._file import SourceFile
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import dedented
from exactdocs.ingestion.constants._asciidoc import (
    _ATTRIBUTE_ENTRY,
    _BLOCK_ANCHOR,
    _BLOCK_ATTRIBUTES,
    _BLOCK_TITLE,
    _CONDITIONAL,
    _DELIMITER,
    _HEADING,
    _INCLUDE,
    _MARK,
    _MAX_CONDITIONALS,
    _MAX_HEADING_LEVEL,
    _MAX_INDENT,
    _SUBSTITUTED,
    _VERBATIM,
)
from exactdocs.ingestion.models import IncludeRefused


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while reading
class Preprocessor:
    """Resolves includes, conditionals, attribute entries and comments (package docs)."""

    context: Context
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
        state = SourceFile(source=source, chain=chain, verbatim=verbatim, pending=pending)
        for line in state.pending:
            if not self._directive(state, line) and all(state.active):
                if state.verbatim:
                    state.out.append(line)
                elif state.delimiter is not None:
                    self._verbatim_line(state, line)
                else:
                    self._line(state, line.rstrip())
        return state.out

    def _directive(self, state: SourceFile, line: str) -> bool:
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

    def _verbatim_line(self, state: SourceFile, line: str) -> None:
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

    def _line(self, state: SourceFile, line: str) -> None:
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
        if kind not in {"ifdef", "ifndef", "ifeval"}:  # endif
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

    def _evaluate(
        self, kind: Literal["ifdef", "ifndef", "ifeval"], target: str, content: str
    ) -> bool:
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
            return compare(self.context.substitute(content))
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
        _, named = attribute_list(options)
        optional = "optional" in f"{named.get('opts', '')},{named.get('options', '')}"
        path = repository_path(target, folder=posixpath.dirname(source))
        chain = (*chain, source)
        checked = include_path(path, chain)
        text = checked if isinstance(checked, IncludeRefused) else self.context.files.read(checked)
        if isinstance(text, IncludeRefused):
            refused = text.reason
            if optional:
                return []
            self.context.notes.append(f"include {path or target}: {refused}")
            said = f"Not included: {target} ({refused})."
            return [said] if verbatim else ["", said, ""]
        lines = selected(text.splitlines(), named)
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
