"""Find the functions of its own module that a builder reaches.

Naming a function or method of the same module reaches it, called or not and whatever its
name, so a helper bound to another name and one passed as a callback are both followed. A
helper in another module is not followed: that module already counts as one origin.

Known limits. The rule misses:

- a method reached through an object whose class is not spelled where it is built, such as a
  parameter, an attribute or the result of another function;
- a method that ``self`` or ``cls`` inherits from a base class, and one reached by ``super()``;
- a helper bound to a class attribute, and one looked up by ``getattr`` or in a container;
- an object bound by ``with``, ``for``, a walrus or unpacking, and one bound in a loop below the
  line that reads it. A nested function sees the names bound above its own definition.

It also follows a helper whose name an ``except`` clause or a ``match`` capture rebinds.
"""

import ast
from collections.abc import Iterator

from archcheck._index import Index
from archcheck._statements import assignments, imports, statements
from archcheck._syntax import definitions, name_of
from archcheck.module import Module


def _path(node: ast.AST) -> str:
    """Spell a chain of attributes, marking each call so that its result is not its callee.

    Args:
        node: Expression that may name a helper.

    Returns:
        ``Wiring().read`` for ``Wiring(settings).read``, or an empty string.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (parent := _path(node.value)):
        return f"{parent}.{node.attr}"
    if isinstance(node, ast.Call) and (callee := _path(node.func)):
        return f"{callee}()"
    return _path(node.value) if isinstance(node, (ast.Subscript, ast.Await)) else ""


def _target(path: str, scope: dict[str, str]) -> str:
    """Replace the first name of a chain with what it stands for.

    Args:
        path: Chain spelled by ``_path``.
        scope: Names visible where the chain is read.

    Returns:
        The qualified chain, or an empty string when the name is a parameter or unknown.
    """
    root, dot, suffix = path.partition(".")
    name = root.rstrip("()")
    target = scope.get(name)
    return f"{target}{root[len(name) :]}{dot}{suffix}" if target else ""


def _bind(module: Module, tree: ast.AST, prefix: str, outer: dict[str, str]) -> dict[str, str]:
    """Add the imports and definitions of one scope to the names it inherits.

    A module also gets its assignments, as they stand once it is loaded. A function gets its
    own while it is read, so that a name stands for the last value bound above its use.

    Args:
        module: Source of relative imports and of the qualified names.
        tree: Module or function.
        prefix: Qualified name of the scope with a trailing dot, empty for the module.
        outer: Names visible from the enclosing scopes.

    Returns:
        Each name with the path it stands for. An empty string hides an outer name.
    """
    scope = dict(outer)
    for node in sorted(statements(tree), key=lambda item: (item.lineno, item.col_offset)):
        scope.update((name, binding) for name, binding, _ in imports(module, node))
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope[node.name] = f"{module.name}.{prefix}{node.name}"
        if not prefix:
            for name, value in assignments(node):
                scope[name] = _target(_path(value), scope)
    return scope


def _enter(
    module: Module,
    tree: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
    prefix: str,
    scope: dict[str, str],
    owner: str,
) -> tuple[str, dict[str, str], str]:
    """Open the scope of a class or function body.

    Args:
        module: Parsed file.
        tree: Definition being entered.
        prefix: Qualified name of the enclosing definition with a trailing dot.
        scope: Names visible around the definition.
        owner: Path of the class when the definition is one of its methods, otherwise empty.

    Returns:
        The prefix, the visible names and the owning class for the statements of the body.
    """
    name = prefix + tree.name
    if isinstance(tree, ast.ClassDef):
        # A method reads the names around its class, never the ones the class body binds.
        return f"{name}.", scope, f"{module.name}.{name}"
    hidden = {arg.arg: "" for arg in ast.walk(tree.args) if isinstance(arg, ast.arg)}
    receiver = [*tree.args.posonlyargs, *tree.args.args][:1]
    if owner and receiver and "staticmethod" not in map(name_of, tree.decorator_list):
        hidden[receiver[0].arg] = owner  # ``self._load`` and ``cls._load`` name a method
    return f"{name}.", _bind(module, tree, f"{name}.", scope | hidden), ""


def _read(tree: ast.AST, scope: dict[str, str], *, local: bool) -> str:
    """Resolve a chain that is read, and hide a local name that is written.

    Args:
        tree: Any syntax node.
        scope: Names visible here, updated in place.
        local: Whether the node belongs to a function body.

    Returns:
        The path a read chain stands for, or an empty string.
    """
    if not isinstance(tree, (ast.Name, ast.Attribute)):
        return ""
    if isinstance(tree, ast.Name) and isinstance(tree.ctx, ast.Store):
        if local:
            scope[tree.id] = ""  # a loop variable is not the helper it is named after
        return ""
    return _target(_path(tree), scope)


def _named(
    module: Module,
    tree: ast.AST,
    prefix: str,
    scope: dict[str, str],
    owner: str,
    inside: tuple[str, ...],
) -> Iterator[tuple[str, str]]:
    """Read every chain of names in source order, in the scope that owns it.

    Args:
        module: Parsed file.
        tree: Subtree to inspect.
        prefix: Qualified name of the enclosing definition with a trailing dot.
        scope: Names visible here.
        owner: Path of the class when the subtree is its body, otherwise empty.
        inside: Functions that enclose the subtree, outermost first.

    Yields:
        An enclosing function and the path one of its chains stands for.
    """
    local = bool(inside) and not owner
    if isinstance(tree, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        if not isinstance(tree, ast.ClassDef):
            inside = (*inside, prefix + tree.name)
        prefix, scope, owner = _enter(module, tree, prefix, scope, owner)
    elif path := _read(tree, scope, local=local):
        for function in inside:
            yield function, path
    # A comprehension binds its variable before its element reads it.
    bound_first = sorted(
        ast.iter_child_nodes(tree), key=lambda child: not isinstance(child, ast.comprehension)
    )
    for child in bound_first:
        yield from _named(module, child, prefix, scope, owner, inside)
    if local and isinstance(tree, ast.stmt):
        for name, value in assignments(tree):
            scope[name] = _target(_path(value), scope)


def reach(module: Module, index: Index) -> dict[str, set[str]]:
    """Follow helper chains to a fixed point, visiting each helper once.

    Args:
        module: Builder source.
        index: Workspace bindings.

    Returns:
        For each function, the functions of this module it reaches at any depth.
    """
    functions = {
        name for node, name, _ in definitions(module.tree) if not isinstance(node, ast.ClassDef)
    }
    calls: dict[str, set[str]] = {name: set() for name in functions}
    top = _bind(module, module.tree, "", {})
    for function, path in _named(module, module.tree, "", top, "", ()):
        resolved = index.resolve(path)
        if index.owner(resolved) != module.name:
            continue
        parts = resolved.removeprefix(module.name).split(".")[1:]
        # The longest match wins: ``Wiring().read.cache`` names the method ``Wiring.read``.
        for end in range(len(parts), 0, -1):
            target = ".".join(part.rstrip("()") for part in parts[:end])
            if target in functions:
                # ``make().name`` reads a result. The call itself is counted where it is made.
                if not parts[end - 1].endswith(")"):
                    calls[function].add(target)
                break
    reached = {}
    for function in functions:
        seen: set[str] = set()
        pending = [function]
        while pending:
            new = calls[pending.pop()] - seen
            seen |= new
            pending.extend(new)
        reached[function] = seen
    return reached
