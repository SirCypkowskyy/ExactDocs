"""Builder width and resolved collaborators."""

import ast
from collections.abc import Iterator
from typing import Any

from archcheck._finding import Finding
from archcheck._index import Index
from archcheck._syntax import definitions, name_of
from archcheck.constants import MAX_OUT
from archcheck.module import Module


def builders(module: Module, index: Index) -> Iterator[tuple[str, dict[str, Any], list[Finding]]]:
    """Measure flat and packaged builders, including class methods.

    Args:
        module: Builder source.
        index: Workspace bindings.

    Yields:
        Qualified builder name, metrics and excesses.
    """
    parts = module.name.split(".")
    if len(parts) < 3 or parts[2] not in {"module", "container"}:
        return
    for node, name, method in definitions(module.tree):
        if isinstance(node, ast.ClassDef) or not node.name.lstrip("_").startswith("build"):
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
            Finding(path=str(module.path), line=node.lineno, rule=metric, symbol=name, value=count)
            for metric, count in (("builder-inputs", width), ("builder-origins", len(owners)))
            if count > MAX_OUT
        ]
        yield f"{module.name}.{name}", {"inputs": width, "origins": sorted(owners)}, findings
