"""Find mixed responsibilities, misplaced constants and implicit package interfaces."""

import ast
from collections.abc import Iterator

from archcheck.constants import DATA_BASES, ENUM_BASES
from archcheck.rules import Rule
from archcheck.source import (
    Index,
    Module,
    Violation,
    assignments,
    constants_in,
    definitions,
    imports,
    is_private,
    name_of,
    statements,
)


def _target(base: ast.expr, module: Module, bindings: dict[str, str]) -> str:
    """Resolve a base class expression to the dotted name it binds.

    Args:
        base: A base in a class statement.
        module: The module the class is in.
        bindings: That module's global names.

    Returns:
        ``pkg.mod.Name`` for an import or a local class; the bare name for a builtin.
    """
    match base:
        case ast.Subscript(value=value):
            return _target(value, module, bindings)
        case ast.Name(id=name):
            # A local class binds to "": name it by its own module.
            return bindings[name] or f"{module.name}.{name}" if name in bindings else name
        case ast.Attribute(value=ast.Name(id=owner), attr=name):
            return f"{bindings.get(owner) or owner}.{name}"
    return name_of(base)


def _declaration(node: ast.ClassDef, layer: str, targets: set[str], known: set[str]) -> bool:
    """Require a suitable declaration shape as well as a matching layer.

    Args:
        node: Candidate declaration.
        layer: Layer declaring the exception.
        targets: The node's bases, resolved (see ``_target``).
        known: Accepted declarations its bases may name, as resolved names.

    Returns:
        Whether this class qualifies for the exception.
    """
    bases = {target.split(".")[-1] for target in targets}
    if layer == "ports":
        return "Protocol" in bases
    if layer == "kinds":  # members only: an enum with behaviour stays in ``models``
        methods = (ast.FunctionDef, ast.AsyncFunctionDef)
        enum = "StrEnum" in bases or bool(targets & known)
        return enum and not any(isinstance(n, methods) for n in node.body)
    if layer == "errors":
        return bool(bases & ENUM_BASES or targets & known) or any(
            b.endswith(("Error", "Warning")) or b == "Exception" for b in bases
        )
    methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    fields = {
        n.target.id
        for n in node.body
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
    }
    if any(isinstance(m, ast.AsyncFunctionDef) or m.name == "__call__" for m in methods):
        return False
    # A bare annotation on a service is not enough. Plain value methods read their fields.
    reads_field = any(
        isinstance(attr, ast.Attribute)
        and attr.attr in fields
        and isinstance(attr.value, ast.Name)
        and attr.value.id == "self"
        and isinstance(attr.ctx, ast.Load)
        for method in methods
        for attr in ast.walk(method)
    )
    return bool(
        bases & DATA_BASES
        or targets & known
        or any(name_of(d) == "dataclass" for d in node.decorator_list)
        or (
            any(m.name == "__init__" for m in methods)
            and any(name == "__slots__" for n in node.body for name, _ in assignments(n))
        )
        or (fields and (not methods or reads_field))
    )


def _interface(module: Module) -> Iterator[Violation]:
    """Compare explicit package exports against imported names.

    Args:
        module: Package initializer.

    Yields:
        Missing, private or mismatched exports.
    """
    imported = set()
    exported = module.exports
    for node in module.tree.body:
        imported.update(
            name
            for name, _, origin in imports(module, node)
            if origin.partition(".")[0] in {module.layout.root, "exactdocs", "exactdocs_kernel"}
        )
        for name, value in assignments(node):
            if name != "__all__" or not isinstance(value, (ast.List, ast.Tuple)):
                continue
            if exported is None or len(exported) != len(value.elts):
                yield Violation(
                    path=str(module.path),
                    line=node.lineno,
                    rule=Rule.INVALID_EXPORT,
                    symbol="__all__",
                )
    path = str(module.path)
    if exported is None and all(
        isinstance(n, ast.Pass)
        or (
            isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)
        )
        for n in module.tree.body
    ):
        return
    if exported is None:
        yield Violation(path=path, line=1, rule=Rule.MISSING_EXPORTS, symbol="__all__")
        return
    for name in sorted(set(exported) ^ imported):
        yield Violation(path=path, line=1, rule=Rule.EXPORT_MISMATCH, symbol=name)
    for name in sorted(set(exported)):
        if is_private(name) or exported.count(name) > 1:
            yield Violation(path=path, line=1, rule=Rule.INVALID_EXPORT, symbol=name)


def inspect_shape(module: Module, index: Index) -> Iterator[Violation]:
    """Report one finding for every offending binding or declaration.

    Args:
        module: Source to analyze.
        index: All import bindings.

    Yields:
        Structural violations with stable symbol names.
    """
    path = str(module.path)
    bindings = index.bindings[module.name]
    classes = [n for n in statements(module.tree) if isinstance(n, ast.ClassDef)]
    layer = module.declaration_layer
    if module.path.stem == "__init__":
        yield from _interface(module)
    yield from _classes(module, index, classes, layer)
    for node in statements(module.tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if module.is_constants or module.path.stem == "__init__":
                yield Violation(
                    path=path,
                    line=node.lineno,
                    rule=Rule.DECLARATION_IN_INTERFACE,
                    symbol=node.name,
                )
            elif module.is_kinds and not isinstance(node, ast.ClassDef):
                yield Violation(
                    path=path, line=node.lineno, rule=Rule.WRONG_DECLARATION, symbol=node.name
                )
            elif not isinstance(node, ast.ClassDef):
                if not classes or (layer == "models" and not is_private(node.name)):
                    continue
                yield Violation(
                    path=path, line=node.lineno, rule=Rule.CLASS_HELPER, symbol=node.name
                )
    if not module.is_constants:
        yield from _misplaced(module, bindings)


def _misplaced(module: Module, bindings: dict[str, str]) -> Iterator[Violation]:
    """Report fixed values outside ``constants``; ``kinds`` keeps the ``Final`` sets of its enums.

    Args:
        module: A module that is not a constants module.
        bindings: Its import aliases.

    Yields:
        One finding per misplaced constant.
    """
    own = {n.name for n in module.tree.body if isinstance(n, ast.ClassDef)}
    for node, name, _, typed, _ in constants_in(module, bindings):
        typing = ast.walk(node.annotation) if isinstance(node, ast.AnnAssign) else ()
        names = {n.id for n in typing if isinstance(n, ast.Name)}
        if not (module.is_kinds and typed and names & own):
            path = str(module.path)
            yield Violation(path=path, line=node.lineno, rule=Rule.MISPLACED_CONSTANT, symbol=name)


def _judged(
    module: Module, index: Index, layer: str, cache: dict[str, set[str]]
) -> Iterator[tuple[ast.ClassDef, bool]]:
    """Judge each top-level class of a declaration module, in order.

    A class may build on an accepted class above it. In a layer split into a package
    (``dtos/_base.py`` next to ``dtos/_query.py``, or under it in ``dtos/_jobs/_lists.py``) it
    may also build on a class that another module of that package defines and that passes this
    check there; a re-import, a function or a rejected class does not count. The package is
    the module's own layer, which for ``bootstrap/settings`` is not the layer it is judged as.

    Args:
        module: A module of a declaration layer.
        index: Import aliases of every module.
        layer: Domain layer.
        cache: Accepted classes per sibling module already judged.

    Yields:
        Each class and whether it qualifies.
    """
    bindings = index.bindings[module.name]
    parts = module.name.split(".")
    home = module.layer
    siblings = ".".join(parts[: parts.index(home) + 1]) + "." if home in parts[:-1] else None
    known: set[str] = set()
    for cls in (n for n in statements(module.tree) if isinstance(n, ast.ClassDef)):
        targets = {_target(base, module, bindings) for base in cls.bases}
        for target in targets:
            owner = target.rpartition(".")[0]
            if siblings and owner.startswith(siblings) and owner != module.name:
                known |= _accepted(owner, index, layer, cache)
        accepted = _declaration(cls, layer, targets, known)
        if accepted:
            known.add(f"{module.name}.{cls.name}")
        yield cls, accepted


def _accepted(name: str, index: Index, layer: str, cache: dict[str, set[str]]) -> set[str]:
    """Classes a sibling module defines that pass the declaration check there.

    Args:
        name: The sibling's module name.
        index: Import aliases of every module.
        layer: Domain layer.
        cache: Results already computed, filled in here.

    Returns:
        Their resolved names; empty when no such module was parsed.
    """
    if name not in cache:
        cache[name] = set()  # a cycle of base classes cannot run, so it accepts nothing
        if (sibling := index.files.get(name)) is not None:
            cache[name] = {
                f"{name}.{cls.name}" for cls, ok in _judged(sibling, index, layer, cache) if ok
            }
    return cache[name]


def _classes(
    module: Module, index: Index, classes: list[ast.ClassDef], layer: str
) -> Iterator[Violation]:
    """Apply the declaration exceptions only at module scope.

    Args:
        module: Enclosing module.
        index: Import aliases.
        classes: Top-level classes.
        layer: Domain layer.

    Yields:
        Unexpected class declarations.
    """
    path = str(module.path)
    if layer in {"kinds", "ports", "errors", "models", "dtos"}:
        for cls, accepted in _judged(module, index, layer, {}):
            if not accepted:
                yield Violation(
                    path=path, line=cls.lineno, rule=Rule.WRONG_DECLARATION, symbol=cls.name
                )
    else:
        for cls in classes[1:]:
            yield Violation(path=path, line=cls.lineno, rule=Rule.EXTRA_CLASS, symbol=cls.name)
    for definition, name, _ in definitions(module.tree):
        if isinstance(definition, ast.ClassDef) and "." in name:
            yield Violation(path=path, line=definition.lineno, rule=Rule.NESTED_CLASS, symbol=name)
