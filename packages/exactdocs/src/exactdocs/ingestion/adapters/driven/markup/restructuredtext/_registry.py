"""Registers the Sphinx directives and roles with docutils."""

import threading
from collections.abc import Iterable

import docutils
from docutils.parsers.rst import Directive, directives, roles

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives import (
    Admonition,
    CodeBlock,
    Content,
    Description,
    Hidden,
    Highlight,
    Include,
    LiteralInclude,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._roles import (
    link_role,
    object_role,
    text_role,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._tables import (
    CsvTable,
    limit_drawn_tables,
)
from exactdocs.ingestion.constants._restructuredtext import (
    _ADMONITION_TITLES,
    _CODE_DIRECTIVES,
    _CODE_ROLES,
    _CONTENT,
    _DESCRIPTIONS,
    _DOMAINS,
    _HIDDEN,
    _LINK_ROLES,
    _PY_ROLES,
    _TEXT_ROLES,
)

_registry_lock = threading.Lock()
_registered: list[str] = []


def register() -> None:
    """Register the Sphinx directives and roles with docutils (once per process)."""
    with _registry_lock:
        if _registered:
            return
        prefixes = ("", *(f"{d}:" for d in _DOMAINS))
        role_functions = (
            (_PY_ROLES | _CODE_ROLES, object_role),
            (_TEXT_ROLES, text_role),
            (_LINK_ROLES, link_role),
        )
        for names, function in role_functions:
            for name in (f"{prefix}{name}" for prefix in prefixes for name in names):
                roles.register_local_role(name, function)
        classes: tuple[tuple[Iterable[str], type[Directive]], ...] = (
            ((f"{prefix}{name}" for prefix in prefixes for name in _DESCRIPTIONS), Description),
            (_CODE_DIRECTIVES, CodeBlock),
            (_HIDDEN, Hidden),
            (_CONTENT, Content),
            (_ADMONITION_TITLES, Admonition),
        )
        for names, directive in classes:
            for name in names:
                directives.register_directive(name, directive)
        directives.register_directive("csv-table", CsvTable)
        limit_drawn_tables()
        directives.register_directive("highlight", Highlight)
        directives.register_directive("include", Include)
        directives.register_directive("literalinclude", LiteralInclude)
        _registered.append(docutils.__version__)
