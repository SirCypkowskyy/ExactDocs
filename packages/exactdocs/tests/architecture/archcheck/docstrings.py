"""Compare the docstrings of changed sources with the ones their base had.

A docstring sits on a module, a class, a function or the assignment above it (a constant or
a field). Each one the base had is paired with its place in the head: the same name in the
same file, then the same name in another changed file, then a definition with the same
signature and body under a new name. A file keeps its place through a rename and when
``x.py`` becomes ``x/__init__.py``. Every head place is paired once, so of two definitions
with one name each keeps its own text.

A place that lost its docstring is ``docstring-removed``. A docstring with fewer words is
``docstring-shortened``, with the changed lines in its message for the reviewer.

Limits:

- A definition that is gone has nothing to compare. Deleting code with its docstring passes.
- A renamed class is found by its body, but its fields and methods are looked up under the
  old class name and count as gone.
- A field or constant has no body, so it is found by name only.
- Comments are not compared.
"""

import ast
import difflib
import inspect
from collections.abc import Iterator

from archcheck._syntax import definitions
from archcheck.diagnostic import Violation
from archcheck.module import Module

type Place = tuple[str, str, str | None, int, str]
"""File, qualified name (empty for the module), docstring, line and body fingerprint."""


def places(module: Module, path: str) -> Iterator[Place]:
    """List everything in a module that can carry a docstring.

    Args:
        module: Parsed source.
        path: File to report, which differs from the module's own after a rename.

    Yields:
        The module, each class and function at any depth, and each assigned name.
    """
    yield path, "", ast.get_docstring(module.tree), 1, ""
    yield from _assigned(module.tree.body, path, "")
    for node, name, _ in definitions(module.tree):
        body = node.body[ast.get_docstring(node) is not None :]
        shape = (getattr(node, "args", None), *getattr(node, "bases", ()), *body)
        mark = "".join(ast.dump(part) for part in shape if part is not None)
        yield path, name, ast.get_docstring(node), node.lineno, mark
        if isinstance(node, ast.ClassDef):
            yield from _assigned(node.body, path, name + ".")


def _assigned(body: list[ast.stmt], path: str, prefix: str) -> Iterator[Place]:
    """Pair each assignment with the string literal on the next line, if any.

    Args:
        body: Statements of a module or class.
        path: File to report.
        prefix: Qualified class name with a trailing dot, or an empty string.

    Yields:
        One place per assigned name.
    """
    for node, following in zip(body, [*body[1:], None], strict=False):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        text = None
        if isinstance(following, ast.Expr) and isinstance(following.value, ast.Constant):
            value = following.value.value
            text = inspect.cleandoc(value) if isinstance(value, str) else None
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            if isinstance(target, ast.Name):
                yield path, prefix + target.id, text, node.lineno, ""


def _pairs(before: list[Place], after: list[Place]) -> Iterator[tuple[Place, Place]]:
    """Give each base place at most one head place, closest match first.

    Args:
        before: Base places, already under their head file name.
        after: Head places.

    Yields:
        Base and head place. A base place whose definition is gone is left out.
    """
    stages = (
        lambda old, new: old[:2] == new[:2],
        lambda old, new: bool(old[1]) and old[1] == new[1],
        lambda old, new: bool(old[4]) and old[4] == new[4],
    )
    pool = list(after)
    for same in stages:
        unpaired = []
        for old in before:
            options = [new for new in pool if same(old, new)]
            if not options:
                unpaired.append(old)
                continue
            match = min(options, key=lambda new: (new[2] != old[2], new[2] is None))
            pool.remove(match)
            yield old, match
        before = unpaired


def lost_docstrings(
    before: list[Module], after: list[Module], renamed: dict[str, str]
) -> list[Violation]:
    """Report each docstring of the base that the head dropped or shortened.

    Args:
        before: Base text of every source the change modified, renamed or deleted.
        after: Head text of every source the change modified, renamed or added.
        renamed: Head path by base path, for the renames the diff detected.

    Returns:
        ``docstring-removed`` and ``docstring-shortened`` findings in path and line order.
    """
    present = {str(module.path) for module in after}
    old: list[Place] = []
    for module in before:
        package = str(module.path.with_suffix("") / "__init__.py")
        path = renamed.get(str(module.path), package if package in present else str(module.path))
        old.extend(places(module, path))
    new = [place for module in after for place in places(module, str(module.path))]
    found = []
    for (_, _, text, _, _), (path, name, kept, line, _) in _pairs(old, new):
        if text is None or kept == text:
            continue
        symbol = name or "module"
        if kept is None:
            found.append(Violation(path=path, line=line, rule="docstring-removed", symbol=symbol))
        elif len(kept.split()) < len(text.split()):
            diff = difflib.unified_diff(text.splitlines(), kept.splitlines(), lineterm="", n=0)
            lines = [row for row in list(diff)[2:] if not row.startswith("@@")]
            found.append(
                Violation(
                    path=path,
                    line=line,
                    rule="docstring-shortened",
                    symbol=symbol,
                    message="\n".join([f"`{symbol}` lost text:", *lines]),
                )
            )
    return sorted(found)
