"""Find mixed responsibilities, misplaced constants and implicit package interfaces."""

import ast
from collections.abc import Iterator

from archcheck._finding import Finding
from archcheck._index import Index
from archcheck._statements import assignments, dotted, imports, statements
from archcheck._syntax import definitions, name_of
from archcheck.constants import CONSTANT_NAME, DATA_BASES, LITERAL_CALLS, TYPE_FACTORIES
from archcheck.module import Module


def _fixed(value: ast.expr, names: dict[str, str]) -> bool:
    """Recognize closed literal expressions without evaluating constructors.

    Args:
        value: Expression on the right of a binding.
        names: Imports and shadowed names.

    Returns:
        Whether the expression describes a fixed value.
    """
    if isinstance(value, ast.Constant):
        return value.value is not Ellipsis
    if isinstance(value, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.JoinedStr)):
        return all(
            _fixed(item, names)
            for item in ast.iter_child_nodes(value)
            if isinstance(item, ast.expr)
        )
    if isinstance(value, (ast.UnaryOp, ast.FormattedValue)):
        return _fixed(value.operand if isinstance(value, ast.UnaryOp) else value.value, names)
    if isinstance(value, ast.BinOp):
        return _fixed(value.left, names) and _fixed(value.right, names)
    if isinstance(value, ast.Call):
        root, _, tail = dotted(value.func).partition(".")
        target = ".".join(filter(None, (names.get(root, root), tail)))
        return target in LITERAL_CALLS and all(
            _fixed(item, names) for item in [*value.args, *(k.value for k in value.keywords)]
        )
    return False


def _constant(node: ast.stmt, name: str, value: ast.expr, names: dict[str, str]) -> bool:
    """Separate fixed values from type declarations and mutable state.

    Args:
        node: Assignment.
        name: Assigned name.
        value: Assigned expression.
        names: Module bindings.

    Returns:
        Whether the binding belongs in constants.
    """
    if name == "__all__" or (isinstance(value, ast.Call) and name_of(value.func) in TYPE_FACTORIES):
        return False
    if isinstance(node, ast.AnnAssign):
        annotation = name_of(node.annotation)
        if names.get(annotation, annotation).split(".")[-1] == "Final":
            return True
        if annotation == "TypeAlias":
            return False
    if CONSTANT_NAME.fullmatch(name):
        return True
    if (isinstance(value, ast.List) and not value.elts) or (
        isinstance(value, ast.Dict) and not value.keys
    ):
        return False
    return _fixed(value, names)


def _declaration(node: ast.ClassDef, layer: str, bindings: dict[str, str], known: set[str]) -> bool:
    """Require a suitable declaration shape as well as a matching layer.

    Args:
        node: Candidate declaration.
        layer: Layer declaring the exception.
        bindings: Import aliases.
        known: Accepted declarations in this file.

    Returns:
        Whether this class qualifies for the exception.
    """
    bases = {(bindings.get(name_of(b)) or name_of(b)).split(".")[-1] for b in node.bases}
    if layer == "ports":
        return "Protocol" in bases
    if layer == "errors":
        return any(b.endswith("Error") or b in known or b == "Exception" for b in bases)
    if any(isinstance(n, ast.AsyncFunctionDef) and n.name == "__call__" for n in node.body):
        return False
    return bool(
        bases & (DATA_BASES | known)
        or any(name_of(d) == "dataclass" for d in node.decorator_list)
        or any(isinstance(n, ast.AnnAssign) for n in node.body)
    )


def _interface(module: Module) -> Iterator[Finding]:
    """Compare explicit package exports against imported names.

    Args:
        module: Package initializer.

    Yields:
        Missing, private or mismatched exports.
    """
    imported = set()
    exported: list[str] | None = None
    for node in module.tree.body:
        imported.update(name for name, _, origin in imports(module, node) if origin != "__future__")
        for name, value in assignments(node):
            if name == "__all__" and isinstance(value, (ast.List, ast.Tuple)):
                exported = [
                    v.value
                    for v in value.elts
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                ]
                if len(exported) != len(value.elts):
                    yield Finding(
                        path=str(module.path),
                        line=node.lineno,
                        rule="invalid-export",
                        symbol="__all__",
                    )
    path = str(module.path)
    if exported is None:
        yield Finding(path=path, line=1, rule="missing-exports", symbol="__all__")
        return
    for name in sorted(set(exported) ^ imported):
        yield Finding(path=path, line=1, rule="export-mismatch", symbol=name)
    for name in sorted(set(exported)):
        if (name.startswith("_") and not name.endswith("__")) or exported.count(name) > 1:
            yield Finding(path=path, line=1, rule="invalid-export", symbol=name)


def inspect_shape(module: Module, index: Index) -> Iterator[Finding]:
    """Report one finding for every offending binding or declaration.

    Args:
        module: Source to analyze.
        index: All import bindings.

    Yields:
        Structural violations with stable symbol names.
    """
    path = str(module.path)
    parts = module.name.split(".")
    bindings = index.bindings[module.name]
    classes = [n for n in statements(module.tree) if isinstance(n, ast.ClassDef)]
    layer = parts[2] if len(parts) > 2 else ""
    if module.path.stem == "__init__":
        yield from _interface(module)
    yield from _classes(module, index, classes, layer)
    for node in statements(module.tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if "constants" in parts or module.path.stem == "__init__":
                yield Finding(
                    path=path, line=node.lineno, rule="declaration-in-interface", symbol=node.name
                )
            elif classes and not isinstance(node, ast.ClassDef):
                yield Finding(path=path, line=node.lineno, rule="class-helper", symbol=node.name)
        if "constants" not in parts:
            for name, value in assignments(node):
                if _constant(node, name, value, bindings):
                    yield Finding(
                        path=path, line=node.lineno, rule="misplaced-constant", symbol=name
                    )


def _classes(
    module: Module, index: Index, classes: list[ast.ClassDef], layer: str
) -> Iterator[Finding]:
    """Apply the declaration exceptions only at module scope.

    Args:
        module: Enclosing module.
        index: Import aliases.
        classes: Top-level classes.
        layer: Domain layer.

    Yields:
        Unexpected class declarations.
    """
    bindings = index.bindings[module.name]
    path = str(module.path)
    accepted: set[str] = set()
    for pos, cls in enumerate(classes):
        if layer in {"ports", "errors", "models", "dtos"}:
            if _declaration(cls, layer, bindings, accepted):
                accepted.add(cls.name)
            else:
                yield Finding(path=path, line=cls.lineno, rule="wrong-declaration", symbol=cls.name)
        elif pos:
            yield Finding(path=path, line=cls.lineno, rule="extra-class", symbol=cls.name)
    for definition, name, _ in definitions(module.tree):
        if isinstance(definition, ast.ClassDef) and "." in name:
            yield Finding(path=path, line=definition.lineno, rule="nested-class", symbol=name)
