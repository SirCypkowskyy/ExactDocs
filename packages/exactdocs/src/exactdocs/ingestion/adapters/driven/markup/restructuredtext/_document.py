"""One article for docutils: its source root, its parse and what was not converted."""

import io

from docutils import nodes
from docutils.core import publish_doctree
from docutils.parsers.rst import Parser

from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup._reader import LimitedReader
from exactdocs.ingestion.adapters.driven.markup._timed import timed_inliner
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import code_language
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.constants._restructuredtext import (
    _CONF,
    _CONTEXT_SETTING,
    _HIGHLIGHT_CONF,
    _LINE_LENGTH_LIMIT,
    _MAX_SOURCE_ROOT_DEPTH,
)
from exactdocs.ingestion.models import IncludeRefused


def context_of(document: nodes.document) -> Context:
    """Return the conversion's context from a document's settings.

    Args:
        document: The document being parsed.

    Returns:
        The context.
    """
    return getattr(document.settings, _CONTEXT_SETTING)


def source_root(context: Context) -> tuple[str, str]:
    """Find the Sphinx source root: the nearest folder above the article with a ``conf.py``.

    Args:
        context: The conversion's context.

    Returns:
        The root ('' for the repository root) and ``conf.py``'s ``highlight_language``.
    """
    parts = context.folder.split("/") if context.folder else []
    for depth in range(len(parts), max(-1, len(parts) - _MAX_SOURCE_ROOT_DEPTH - 1), -1):
        folder = "/".join(parts[:depth])
        found = context.files.read(f"{folder}/{_CONF}" if folder else _CONF)
        if not isinstance(found, IncludeRefused):
            match = _HIGHLIGHT_CONF.search(found)
            return folder, code_language(match[1]) if match else ""
    return "", ""


def parse(source: str, context: Context) -> nodes.document:
    """Parse reStructuredText with the context in the settings; nothing is read or reported.

    Args:
        source: The text.
        context: The conversion's context.

    Returns:
        The document tree.
    """
    return publish_doctree(
        source,
        source_path=context.path,
        reader=LimitedReader(),
        parser=Parser(inliner=timed_inliner()),
        settings_overrides={
            "report_level": 5,
            "halt_level": 5,
            "warning_stream": io.StringIO(),
            "file_insertion_enabled": False,
            "raw_enabled": False,
            "_disable_config": True,
            "doctitle_xform": False,
            "sectsubtitle_xform": False,
            "docinfo_xform": False,
            "syntax_highlight": "none",
            "smart_quotes": False,
            "pep_references": False,
            "rfc_references": False,
            "line_length_limit": _LINE_LENGTH_LIMIT,
            "input_encoding": "unicode",
            "language_code": "en",
            _CONTEXT_SETTING: context,
        },
    )


def problems(context: Context) -> tuple[str, ...]:
    """Say what of the file was not converted, in one line.

    Args:
        context: The conversion's context.

    Returns:
        One problem, or none.
    """
    said: list[str] = []
    if context.unknown_directives:
        said.append(f"unknown directives kept as text: {', '.join(context.unknown_directives)}")
    if context.unknown_roles:
        said.append(f"unknown roles shown as code: {', '.join(context.unknown_roles)}")
    said.extend(context.notes)
    return markup_problem("reStructuredText", said)
