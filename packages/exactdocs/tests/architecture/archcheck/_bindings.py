"""Check module-level constant declarations."""

import ast
from collections.abc import Iterator
from pathlib import PurePosixPath

from archcheck._syntax import _followed_by_docstring, _name
from archcheck.constants import CONSTANT_NAME
from archcheck.models import Location, Violation


def _is_constants_module(path: PurePosixPath) -> bool:
    """Tell whether constants may be defined in ``path``.

    Args:
        path: The module's path.

    Returns:
        True for ``constants.py`` and for any module inside a ``constants/`` package.
    """
    return path.name == "constants.py" or "constants" in path.parts[:-1]


def _module_bodies(body: list[ast.stmt]) -> Iterator[list[ast.stmt]]:
    """The module body and the bodies of its top-level ``if``/``try``/``with`` blocks.

    Args:
        body: A module body (or a block's body, for the recursion).

    Yields:
        Each statement list whose assignments define module-level names.
    """
    yield body
    for node in body:
        blocks: list[list[ast.stmt]] = []
        match node:
            case ast.If(body=then, orelse=orelse):
                blocks = [then, orelse]
            case ast.Try(body=tried, orelse=orelse, finalbody=final, handlers=handlers):
                blocks = [tried, orelse, final, *(handler.body for handler in handlers)]
            case ast.With(body=inner):
                blocks = [inner]
        for block in blocks:
            yield from _module_bodies(block)


def _assignments(tree: ast.Module) -> Iterator[tuple[ast.stmt, bool, str, bool, bool]]:
    """Module-level assignments to names, one per assigned name.

    ``A, B = 1, 2`` and ``A = B = 1`` yield both names (as untyped), and assignments inside
    top-level ``if``/``try``/``with`` blocks count. Type definitions (``NewType``, ``TypeVar``)
    are not values and are skipped.

    Args:
        tree: The parsed module.

    Yields:
        The statement, whether a docstring follows it, the name, whether it is annotated
        ``Final`` and whether that annotation names the type (``Final[int]``).
    """
    for body in _module_bodies(tree.body):
        for node, documented in _followed_by_docstring(body):
            match node:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation):
                    final = _name(annotation) == "Final"
                    typed = final and isinstance(annotation, ast.Subscript)
                    yield node, documented, name, final, typed
                case ast.Assign(value=ast.Call(func=func)) if _name(func) in {"NewType", "TypeVar"}:
                    continue
                case ast.Assign(targets=targets):
                    for target in targets:
                        names = target.elts if isinstance(target, ast.Tuple) else [target]
                        for each in names:
                            if isinstance(each, ast.Name):
                                yield node, documented, each.id, False, False


def _check_constants(path: PurePosixPath, tree: ast.Module) -> Iterator[Violation]:
    """Constants live in constants modules, are ``Final[...]`` and have a docstring.

    Args:
        path: The module's path.
        tree: The parsed module.

    Yields:
        Every broken constants rule.
    """
    in_constants = _is_constants_module(path)
    for node, documented, name, final, typed in _assignments(tree):
        if name == "__all__" or not (final or in_constants or CONSTANT_NAME.match(name)):
            continue
        where: Location = {"path": str(path), "line": node.lineno}
        if not in_constants:
            yield Violation(
                **where,
                rule="constant-outside-constants",
                message=f"move `{name}` to the package's `constants.py` (or `constants/`)",
            )
        if not typed:
            yield Violation(
                **where,
                rule="constant-not-final",
                message=f"annotate `{name}` as `Final[<type>]`",
            )
        if not documented:
            yield Violation(
                **where,
                rule="constant-without-docstring",
                message=f'add a """docstring""" on the line after `{name}`',
            )
