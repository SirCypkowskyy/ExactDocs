"""Find the definitions of its own module that a builder reaches.

Naming a function or class of the same module reaches it, called or not and whatever its
name. A helper bound to another name and one passed as a callback are both followed. A class
stands for its whole body and every method, so building it reaches ``__init__`` and
``__post_init__``, and so does a parameter or a class field annotated with it. ``self`` and
``cls`` reach the one method or annotated field they name, and ``cls(...)`` the constructors.
A helper in another module is not followed: that module already counts as one origin.

Names are resolved the way ``Index.scope`` binds them, whatever the order of the statements.
A parameter, a local assignment and a lambda argument hide a helper of the same name. A loop,
``with``, comprehension, ``except`` or ``match`` that rebinds the name does not, so the rule
may count a helper the builder never reaches.

Known limits. The rule misses:

- a method that ``self`` or ``cls`` inherits from a base class, and one reached by ``super()``;
- an object kept on ``self`` without an annotated class field, and a helper bound to a class
  attribute;
- a class spelled only in a string annotation;
- a value built at module level without a helper and read through its name, and a helper
  looked up by ``getattr`` or in a container.
"""

import ast
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from dataclasses import replace

from archcheck._index import Index
from archcheck._reach._scope import Scope
from archcheck._statements import assignments, dotted, statements
from archcheck._syntax import definitions, name_of
from archcheck.module import Module

type Fields = dict[str, dict[str, set[str]]]
"""For each class, with a trailing dot, the definitions its annotated fields name."""


def _top(module: Module) -> dict[str, str]:
    """Name the module's definitions, then the aliases bound to them, in source order.

    Args:
        module: Builder source.

    Returns:
        Each module-level name with the definition it stands for. ``made = _helper()`` and
        ``made = _helper`` both stand for ``_helper``.
    """
    ordered = sorted(statements(module.tree), key=lambda item: (item.lineno, item.col_offset))
    names = {
        node.name: node.name
        for node in ordered
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
    }
    for node in ordered:
        for name, value in assignments(node):
            made = value.func if isinstance(value, ast.Call) else value
            names[name] = names.get(dotted(made).partition(".")[0], "")
    return names


def _fields(module: Module, top: dict[str, str]) -> Fields:
    """Read the annotation of every class field.

    Args:
        module: Builder source.
        top: Module-level names.

    Returns:
        The definitions of this module that each field's annotation names.
    """
    return {
        f"{name}.": {
            item.target.id: {
                top[part.id]
                for part in ast.walk(item.annotation)
                if isinstance(part, ast.Name) and top.get(part.id)
            }
            for item in node.body
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
        }
        for node, name, _ in definitions(module.tree)
        if isinstance(node, ast.ClassDef)
    }


def _enter(
    module: Module, tree: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, scope: Scope
) -> Scope:
    """Open the scope of a class or function body.

    Args:
        module: Parsed file.
        tree: Definition being entered.
        scope: Names visible around the definition.

    Returns:
        The names visible to the statements of the body.
    """
    name = scope.prefix + tree.name
    inside = (*scope.inside, name)
    if isinstance(tree, ast.ClassDef):
        # A method reads the names around its class, never the ones the class body binds.
        return Scope(names=scope.names, prefix=f"{name}.", owner=name, inside=inside)
    names = scope.names | dict.fromkeys(Index.scope(module, tree), "")
    receiver = [*tree.args.posonlyargs, *tree.args.args][:1]
    if scope.owner and receiver and "staticmethod" not in map(name_of, tree.decorator_list):
        names[receiver[0].arg] = f"{scope.owner}."  # ``self._load`` and ``cls._load``
    return Scope(names=names, prefix=f"{name}.", inside=inside)


def _targets(tree: ast.AST, scope: Scope, known: AbstractSet[str], fields: Fields) -> Iterator[str]:
    """Resolve one node to the definitions of this module it names.

    Args:
        tree: Any syntax node.
        scope: Names visible here.
        known: Qualified names of the module's classes and functions.
        fields: Definitions named by each class field's annotation.

    Yields:
        A function, a whole class, or the method or field a receiver names.
    """
    if isinstance(tree, ast.Call):
        base = scope.names.get(dotted(tree.func), "")
        if base.endswith("."):  # ``cls(...)`` builds the class
            made = (base + name for name in ("__init__", "__post_init__", "__new__"))
            yield from (name for name in made if name in known)
    elif isinstance(tree, (ast.Name, ast.Attribute)):
        root, _, rest = dotted(tree).partition(".")
        base, attr = scope.names.get(root, ""), rest.partition(".")[0]
        if not base.endswith("."):
            yield from filter(None, [base])
        elif base + attr in known:
            yield base + attr
        else:
            yield from fields.get(base, {}).get(attr, ())


def _named(
    module: Module, tree: ast.AST, scope: Scope, known: AbstractSet[str], fields: Fields
) -> Iterator[tuple[str, str]]:
    """Read every name in the scope that owns it.

    Args:
        module: Parsed file.
        tree: Subtree to inspect.
        scope: Names visible here.
        known: Qualified names of the module's classes and functions.
        fields: Definitions named by each class field's annotation.

    Yields:
        An enclosing definition and a definition one of its names stands for.
    """
    if isinstance(tree, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        scope = _enter(module, tree, scope)
    elif isinstance(tree, ast.Lambda):
        hidden = {arg.arg: "" for arg in ast.walk(tree.args) if isinstance(arg, ast.arg)}
        scope = replace(scope, names=scope.names | hidden)
    for target in _targets(tree, scope, known, fields):
        for definition in scope.inside:
            yield definition, target
    for child in ast.iter_child_nodes(tree):
        yield from _named(module, child, scope, known, fields)


def reach(module: Module) -> dict[str, set[str]]:
    """Follow helper chains to a fixed point, visiting each definition once.

    Args:
        module: Builder source.

    Returns:
        For each class and function, the definitions of this module it reaches at any depth.
    """
    top = _top(module)
    known = {name for _, name, _ in definitions(module.tree)}
    calls: dict[str, set[str]] = {name: set() for name in known}
    for definition, target in _named(
        module, module.tree, Scope(names=top), known, _fields(module, top)
    ):
        calls[definition].add(target)
    reached = {}
    for definition in known:
        seen: set[str] = set()
        pending = [definition]
        while pending:
            new = calls[pending.pop()] - seen
            seen |= new
            pending.extend(new)
        reached[definition] = seen
    return reached
