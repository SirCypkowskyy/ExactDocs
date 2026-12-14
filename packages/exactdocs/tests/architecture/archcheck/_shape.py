"""Find mixed responsibilities, misplaced constants and implicit package interfaces."""

import ast
from collections.abc import Iterator

from archcheck._bindings import constants_in
from archcheck._index import Index
from archcheck._statements import assignments, imports, statements
from archcheck._syntax import definitions, is_private, name_of
from archcheck.constants import DATA_BASES, ENUM_BASES
from archcheck.diagnostic import Violation
from archcheck.module import Module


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
        return bool(bases & ENUM_BASES) or any(
            b.endswith(("Error", "Warning")) or b in known or b == "Exception" for b in bases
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
        bases & (DATA_BASES | known)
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
                    path=str(module.path), line=node.lineno, rule="invalid-export", symbol="__all__"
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
        yield Violation(path=path, line=1, rule="missing-exports", symbol="__all__")
        return
    for name in sorted(set(exported) ^ imported):
        yield Violation(path=path, line=1, rule="export-mismatch", symbol=name)
    for name in sorted(set(exported)):
        if is_private(name) or exported.count(name) > 1:
            yield Violation(path=path, line=1, rule="invalid-export", symbol=name)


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
                    path=path, line=node.lineno, rule="declaration-in-interface", symbol=node.name
                )
            elif not isinstance(node, ast.ClassDef):
                if not classes or (layer == "models" and not is_private(node.name)):
                    continue
                yield Violation(path=path, line=node.lineno, rule="class-helper", symbol=node.name)
    if not module.is_constants:
        for node, name, *_ in constants_in(module, bindings):
            yield Violation(path=path, line=node.lineno, rule="misplaced-constant", symbol=name)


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
    bindings = index.bindings[module.name]
    path = str(module.path)
    accepted: set[str] = set()
    if module.path.parent.name == layer:
        # A layer split into a package: a base from a sibling module is checked in its own file.
        package = module.name.rpartition(".")[0]
        accepted = {name for name, target in bindings.items() if target.startswith(f"{package}.")}
    for pos, cls in enumerate(classes):
        if layer in {"ports", "errors", "models", "dtos"}:
            if _declaration(cls, layer, bindings, accepted):
                accepted.add(cls.name)
            else:
                yield Violation(
                    path=path, line=cls.lineno, rule="wrong-declaration", symbol=cls.name
                )
        elif pos:
            yield Violation(path=path, line=cls.lineno, rule="extra-class", symbol=cls.name)
    for definition, name, _ in definitions(module.tree):
        if isinstance(definition, ast.ClassDef) and "." in name:
            yield Violation(path=path, line=definition.lineno, rule="nested-class", symbol=name)
