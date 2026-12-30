"""Sphinx's roles, and the text a role shows."""

import posixpath
import re
from collections.abc import Mapping, Sequence

from docutils import nodes, utils
from docutils.parsers.rst.states import Inliner

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import context_of
from exactdocs.ingestion.constants._restructuredtext import (
    _CALLABLE_ROLES,
    _EXPLICIT_TITLE,
    _LITERAL_ROLES,
    _PY_ROLES,
    _REF_ATTRIBUTE,
    _ROLE_TEXT,
    _TITLED_ATTRIBUTE,
)

type _Options = Mapping[str, str | None]
type _RoleResult = tuple[list[nodes.Node], list[nodes.system_message]]


def _split_title(text: str) -> tuple[str | None, str]:
    """Split a role's ``title <target>``.

    Args:
        text: The role's text, unescaped.

    Returns:
        The explicit title (None without one) and the target.
    """
    match = _EXPLICIT_TITLE.match(text)
    if match:
        return match[1], match[2].strip()
    return None, text.strip()


def _object_name(role: str, target: str) -> str:
    """Show an object reference as Sphinx does: ``~a.b.C`` is ``C``, ``.C`` is ``C``.

    Args:
        role: The role, without its domain.
        target: The target as written.

    Returns:
        The text shown (``f()`` for a function or method).
    """
    target = target.lstrip("!")
    if target.startswith("~"):
        target = target[1:].rsplit(".", 1)[-1]
    target = target.lstrip(".")
    if role in _CALLABLE_ROLES and not target.endswith(")"):
        target += "()"
    return target


def _shown(text: str, role: str) -> str:
    """The text a role shows: its explicit title, else its target as the role shows it.

    Args:
        text: The role's text, unescaped.
        role: The role, without its domain.

    Returns:
        The text (all of it for a role that is no reference).
    """
    if role in _LITERAL_ROLES:
        return text.strip()
    title, target = _split_title(text)
    if title is not None:
        return title
    return _object_name(role, target) if role in _PY_ROLES else target


def object_role(
    name: str, rawtext: str, text: str, lineno: int, inliner: Inliner,
    options: _Options | None = None, content: Sequence[str] = (),
) -> _RoleResult:  # fmt: skip
    """``:class:``, ``:func:``, ``:meth:``... and Sphinx's code roles: the name as code.

    Args:
        name: The role as written (``py:class``).
        rawtext: The whole role.
        text: Its text.
        lineno: Its line.
        inliner: docutils' inline parser.
        options: The role's options.
        content: The role's content.

    Returns:
        A literal node, and no messages.
    """
    del lineno, inliner, options, content
    shown = _shown(utils.unescape(text), name.lower().rsplit(":", 1)[-1])
    return [nodes.literal(rawtext, shown)], []


def text_role(
    name: str, rawtext: str, text: str, lineno: int, inliner: Inliner,
    options: _Options | None = None, content: Sequence[str] = (),
) -> _RoleResult:  # fmt: skip
    """``:term:``, ``:guilabel:``, ``:abbr:``...: the text, without its target or explanation.

    Args:
        name: The role as written.
        rawtext: The whole role.
        text: Its text.
        lineno: Its line.
        inliner: docutils' inline parser.
        options: The role's options.
        content: The role's content.

    Returns:
        A text node, and no messages.
    """
    del lineno, inliner, options, content
    role = name.lower().rsplit(":", 1)[-1]
    shown = _shown(utils.unescape(text), role)
    if role == "abbr":
        shown = re.sub(r"\s*\([^()]*\)$", "", shown)
    return [nodes.inline(rawtext, shown.replace("&", "").strip())], []


def link_role(
    name: str, rawtext: str, text: str, lineno: int, inliner: Inliner,
    options: _Options | None = None, content: Sequence[str] = (),
) -> _RoleResult:  # fmt: skip
    """``:ref:`` and ``:numref:`` (a label), ``:doc:`` and ``:download:`` (a file).

    A ``:ref:`` is resolved once the document's sections are known (``_REF_ATTRIBUTE``); a
    ``:doc:`` links to the ``.rst`` file it names.

    Args:
        name: The role as written.
        rawtext: The whole role.
        text: Its text.
        lineno: Its line.
        inliner: docutils' inline parser.
        options: The role's options.
        content: The role's content.

    Returns:
        A reference node (plain text when the target cannot be a link), and no messages.
    """
    del lineno, options, content
    context = context_of(inliner.document)
    role = name.lower().rsplit(":", 1)[-1]
    title, target = _split_title(utils.unescape(text))
    target = target.lstrip("!~")
    if role in {"ref", "numref"}:
        node = nodes.reference(rawtext, title or target)
        node[_REF_ATTRIBUTE] = target.lower()
        node[_TITLED_ATTRIBUTE] = title is not None
        return [node], []
    path = context.resolve(target if role == "download" else f"{target}.rst")
    shown = title or posixpath.basename(target) or target
    if path is None:
        return [nodes.inline(rawtext, shown)], []
    return [nodes.reference(rawtext, shown, refuri=context.link(path))], []


def role_shown(node: nodes.problematic) -> str | None:
    """The text an unknown role shows (its title, else its target as an object name).

    Args:
        node: Markup docutils could not resolve.

    Returns:
        The text, or None when it is not a role.
    """
    match = _ROLE_TEXT.match(node.astext())
    return _shown(utils.unescape(match[2]), "obj") if match else None
