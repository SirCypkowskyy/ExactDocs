"""Reading sources without importing them: modules, their syntax, bindings and diagnostics."""

from archcheck.source._bindings import constants_in
from archcheck.source._diagnostic import Violation
from archcheck.source._index import Index
from archcheck.source._layout import Layout
from archcheck.source._module import Module
from archcheck.source._sources import by_name, parse, read_sources
from archcheck.source._statements import assignments, bodies, dotted, imports, statements
from archcheck.source._syntax import (
    arg_entries,
    attribute_docstrings,
    definitions,
    docstring_text,
    followed_by_docstring,
    is_docstring,
    is_private,
    literal_true,
    name_of,
    sections,
)

__all__ = [
    "Index",
    "Layout",
    "Module",
    "Violation",
    "arg_entries",
    "assignments",
    "attribute_docstrings",
    "bodies",
    "by_name",
    "constants_in",
    "definitions",
    "docstring_text",
    "dotted",
    "followed_by_docstring",
    "imports",
    "is_docstring",
    "is_private",
    "literal_true",
    "name_of",
    "parse",
    "read_sources",
    "sections",
    "statements",
]
