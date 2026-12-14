"""Compare the docstrings of changed sources with the ones their base had.

A docstring sits on a module, a class, a function or the statement above it: a constant, a
field or a ``type`` alias, also inside a module-level ``if`` or ``try``. Each one the base
had is paired with its place in the head, closest match first:

1. the same name in the same file. A file keeps its place through a rename, and the module
   docstring of ``x.py`` belongs to ``x/__init__.py`` once that exists.
2. the same name in another changed file, when it has a docstring there or the same
   signature and body (for an assignment, the same statement). An undocumented, different
   definition that shares the name is no move.
3. a class or function with the same signature and body under a new name.

Docstrings are left out of the body that is compared, and so is one leading underscore of
every name: a base class or helper has to become public when its users move to other
modules. For the same reason step 2 reads ``_Query.limit`` and ``Query.limit`` as one name.
A move that drops the text is therefore still a move. Every head place is paired once, so of
two definitions with one name each keeps its own text. Among several candidates the one
with the same signature and body wins, then the one with the same text.

A place that lost its docstring is ``docstring-removed``, and text without a word counts as
lost. A docstring with fewer words is ``docstring-shortened``. A documented place that found
no pair is ``docstring-gone``. The last two carry the lost lines for the reviewer.

Limits:

- Word count is the whole measure of shortening. Filler of the same length passes unseen.
- A definition that was renamed and edited in one change has no pair. Its text is printed as
  ``docstring-gone`` and does not fail, like the text of deleted code.
- A class renamed beyond a leading underscore is found by its body, but its fields are
  looked up under the old class name and count as gone.
- Comments are not compared.
"""

import ast
import copy
import difflib
import inspect
from collections.abc import Iterator
from dataclasses import replace

from archcheck._place import Place
from archcheck._statements import assignments, bodies
from archcheck._syntax import attribute_docstrings, definitions, docstring_text
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def places(module: Module, path: str) -> Iterator[Place]:
    """List everything in a module that can carry a docstring.

    Args:
        module: Parsed source.
        path: File to report, which differs from the module's own after a rename.

    Yields:
        The module first, then each assigned name, class and function at any depth.
    """
    yield Place(path=path, name="", text=_words(ast.get_docstring(module.tree)), line=1, shape="")
    yield from _assigned(module.tree, path, "")
    for node, name, _ in definitions(module.tree):
        parts = (getattr(node, "args", None), *getattr(node, "bases", ()), *node.body)
        mark = "".join(_shape(part) for part in parts if part and docstring_text(part) is None)
        text = _words(ast.get_docstring(node))
        yield Place(path=path, name=name, text=text, line=node.lineno, shape=mark)
        if isinstance(node, ast.ClassDef):
            yield from _assigned(node, path, name + ".")


def _shape(node: ast.AST) -> str:
    """Dump a piece of syntax the way it reads after a move to another module.

    Args:
        node: Signature, base class or statement.

    Returns:
        The dump without docstrings, with one leading underscore dropped from every name:
        ``private-symbol`` makes ``_Dto`` public once its subclasses sit in other modules.
    """
    bare = copy.deepcopy(node)
    for part in ast.walk(bare):
        if isinstance(body := getattr(part, "body", None), list):
            body[:] = [item for item in body if docstring_text(item) is None]
        if isinstance(part, ast.Name):
            part.id = part.id.removeprefix("_")
    return ast.dump(bare)


def _words(text: str | None) -> str | None:
    """Treat a docstring without a single word as absent.

    Args:
        text: Raw docstring, or None.

    Returns:
        The cleaned text, or None when there is nothing to read.
    """
    return inspect.cleandoc(text) if text and text.split() else None


def _assigned(scope: ast.AST, path: str, prefix: str) -> Iterator[Place]:
    """Pair each assignment with the string literal on the next line, if any.

    Args:
        scope: Module or class. Its ``if``, ``try`` and ``with`` blocks are read too.
        path: File to report.
        prefix: Qualified class name with a trailing dot, or an empty string.

    Yields:
        One place per assigned name, annotated field and ``type`` alias.
    """
    for body in bodies(scope):
        for node, text in attribute_docstrings(body):
            names = [name for name, _ in assignments(node)]
            if isinstance(node, ast.TypeAlias):
                names = [node.name.id]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names = [node.target.id]
            for name in names:
                yield Place(
                    path=path,
                    name=prefix + name,
                    text=_words(text),
                    line=node.lineno,
                    shape=_shape(node),
                    assigned=True,
                )


def _pairs(before: list[Place], after: list[Place]) -> Iterator[tuple[Place, Place | None]]:
    """Give each base place at most one head place, closest match first.

    Args:
        before: Base places, already under their head file name.
        after: Head places.

    Yields:
        Base and head place, or None for a base place whose definition found no pair.
    """
    stages = (
        lambda old, new: (old.path, old.name) == (new.path, new.name),
        lambda old, new: (
            bool(old.name)
            and old.name.removeprefix("_") == new.name.removeprefix("_")
            and (old.shape == new.shape or new.text is not None)
        ),
        lambda old, new: bool(old.shape) and not old.assigned and old.shape == new.shape,
    )
    pool = list(after)
    for same in stages:
        unpaired = []
        for old in before:
            options = [new for new in pool if same(old, new)]
            if not options:
                unpaired.append(old)
                continue
            match = min(
                options,
                key=lambda new: (new.shape != old.shape, new.text != old.text, new.text is None),
            )
            pool.remove(match)
            yield old, match
        before = unpaired
    yield from ((old, None) for old in before)


def _lost(rule: Rule, place: Place, lead: str, lines: list[str]) -> Violation:
    """Build a finding that shows the lost lines under one lead line.

    Args:
        rule: Rule name.
        place: Where the finding is reported.
        lead: What happened to the place.
        lines: Lost text, one diff line each.

    Returns:
        The finding, with the lines in its message.
    """
    symbol = place.name or "module"
    message = "\n".join([f"`{symbol}` {lead}", *lines])
    return Violation(path=place.path, line=place.line, rule=rule, symbol=symbol, message=message)


def lost_docstrings(
    before: list[Module], after: list[Module], renamed: dict[str, str]
) -> list[Violation]:
    """Report each docstring of the base that the head dropped, shortened or left behind.

    Args:
        before: Base text of every source the change modified, renamed or deleted.
        after: Head text of every source the change modified, renamed or added.
        renamed: Head path by base path, for the renames the diff detected.

    Returns:
        ``docstring-removed``, ``docstring-shortened`` and ``docstring-gone`` findings in
        path and line order.
    """
    present = {str(module.path) for module in after}
    old: list[Place] = []
    for module in before:
        own = str(module.path)
        package = str(module.path.with_suffix("") / "__init__.py")
        home = package if package in present else renamed.get(own, own)
        top, *rest = places(module, renamed.get(own, home))
        old += [replace(top, path=home), *rest]
    new = [place for module in after for place in places(module, str(module.path))]
    found = []
    for base, head in _pairs(old, new):
        if base.text is None:
            continue
        if head is None:
            lines = [f"-{row}" for row in base.text.splitlines()]
            found.append(_lost(Rule.DOCSTRING_GONE, base, "is gone with its text:", lines))
        elif head.text is None:
            found.append(
                Violation(
                    path=head.path,
                    line=head.line,
                    rule=Rule.DOCSTRING_REMOVED,
                    symbol=head.name or "module",
                )
            )
        elif len(head.text.split()) < len(base.text.split()):
            diff = difflib.unified_diff(
                base.text.splitlines(), head.text.splitlines(), lineterm="", n=0
            )
            lines = [row for row in list(diff)[2:] if not row.startswith("@@")]
            found.append(_lost(Rule.DOCSTRING_SHORTENED, head, "lost text:", lines))
    return sorted(found)
