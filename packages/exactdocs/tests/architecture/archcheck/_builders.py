"""Builder width and resolved collaborators."""

import ast
from collections.abc import Iterator

from archcheck._builder_metrics import BuilderMetrics
from archcheck._index import Index
from archcheck._syntax import definitions, name_of
from archcheck.constants import MAX_OUT
from archcheck.diagnostic import Violation
from archcheck.module import Module


def builders(module: Module, index: Index) -> Iterator[tuple[str, BuilderMetrics, list[Violation]]]:
    """Measure flat and packaged builders, including class methods.

    Args:
        module: Builder source.
        index: Workspace bindings.

    Yields:
        Qualified builder name, metrics and excesses.
    """
    if module.domain != "bootstrap" and module.layer not in {"module", "container"}:
        return
    for node, name, method in definitions(module.tree):
        if isinstance(node, ast.ClassDef) or not _builds(node):
            continue
        args = node.args
        positional = [*args.posonlyargs, *args.args]
        if (
            method
            and positional
            and positional[0].arg in {"self", "cls"}
            and not any(name_of(d) == "staticmethod" for d in node.decorator_list)
        ):
            positional = positional[1:]
        width = (
            len(positional)
            + len(args.kwonlyargs)
            + int(args.vararg is not None)
            + int(args.kwarg is not None)
        )
        owners = {index.owner(index.resolve(ref)) for _, ref in index.uses(module, node)} - {
            "",
            module.name,
        }
        findings = [
            Violation(
                path=str(module.path), line=node.lineno, rule=metric, symbol=name, value=count
            )
            for metric, count in (("builder-inputs", width), ("builder-origins", len(owners)))
            if count > MAX_OUT
        ]
        yield (
            f"{module.name}.{name}",
            BuilderMetrics(inputs=width, origins=sorted(owners)),
            findings,
        )


def _builds(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Include factories that delegate to builders under a different name.

    Args:
        node: Definition in the composition root or a domain module.

    Returns:
        Whether its name or construction calls identify it as a builder.
    """
    if node.name.lstrip("_").startswith("build"):
        return True
    for child in ast.walk(node):
        if isinstance(child, ast.Call) and name_of(child.func).lstrip("_").startswith("build"):
            return True
        if isinstance(child, ast.Return) and isinstance(child.value, ast.Call):
            constructor = name_of(child.value.func).lstrip("_")
            if constructor[:1].isupper():
                return True
    return False
