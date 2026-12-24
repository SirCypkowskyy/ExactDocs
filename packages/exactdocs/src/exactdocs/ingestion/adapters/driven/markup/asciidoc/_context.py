"""What converting one AsciiDoc file knows and collects."""

import posixpath
import re
from dataclasses import dataclass, field

from exactdocs.ingestion.adapters.driven.markup._repeats import Repeats
from exactdocs.ingestion.constants._asciidoc import (
    _ATTRIBUTE_REFERENCE,
    _BUILTIN_ATTRIBUTES,
    _MAX_ATTRIBUTE_PASSES,
)
from exactdocs.ingestion.ports.driven import IncludedFiles


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class Context(Repeats):
    """What one conversion knows and collects."""

    path: str
    """The article's repository path."""
    files: IncludedFiles
    """Reads the files ``include::`` names."""
    attributes: dict[str, str] = field(default_factory=dict)
    """The attributes defined so far, by name."""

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
            return found if self.spend(len(found), "attribute references") else match[0]

        for _ in range(_MAX_ATTRIBUTE_PASSES):
            if "{" not in text:
                break
            replaced = _ATTRIBUTE_REFERENCE.sub(value, text)
            if replaced == text:
                break
            text = replaced
        return text
