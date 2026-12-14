"""Builder width and resolved collaborators."""

import ast
from collections.abc import Iterator

from archcheck._builder_metrics import BuilderMetrics
from archcheck._builder_tuples import positional_results
from archcheck._index import Index
from archcheck._syntax import definitions, name_of
from archcheck.constants import DICTATED_RESULTS, MAX_OUT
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
    registered = {
        item.value.args[0].id
        for item in module.tree.body
        if isinstance(item, ast.Expr)
        and isinstance(item.value, ast.Call)
        and name_of(item.value.func) == "command"
        and item.value.args
        and isinstance(item.value.args[0], ast.Name)
    }
    for node, name, method in definitions(module.tree):
        if isinstance(node, ast.ClassDef):
            continue
        cli = name in registered or any(name_of(d) == "command" for d in node.decorator_list)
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
            if count > MAX_OUT and not (cli and metric == "builder-inputs")
        ]
        qualified = f"{module.name}.{name}"
        findings.extend(
            Violation(path=str(module.path), line=line, rule="builder-tuple", symbol=name)
            for line in positional_results(node, module, index)
            if qualified not in DICTATED_RESULTS
        )
        yield (
            qualified,
            BuilderMetrics(inputs=width, origins=sorted(owners)),
            findings,
        )
