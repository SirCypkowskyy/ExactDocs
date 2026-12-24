"""The options of a directive, all taken as text."""

from collections import UserDict
from collections.abc import Callable

from docutils.parsers.rst import directives


class AnyOptions(UserDict[str, Callable[[str], str]]):
    """A directive ``option_spec`` that takes every option as text: Sphinx has many we ignore.

    It is never empty (docutils reads no options for an empty spec).
    """

    def __missing__(self, key: str) -> Callable[[str], str]:
        """Take an option this spec does not name.

        Args:
            key: The option's name.

        Returns:
            docutils' converter that keeps the value as text (or None).
        """
        del key
        return directives.unchanged


any_options = AnyOptions({"caption": directives.unchanged})
