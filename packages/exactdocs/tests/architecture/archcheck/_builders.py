"""Builder width and resolved collaborators, direct and through local helpers."""

import ast
from collections.abc import Iterator

from archcheck._builder_metrics import BuilderMetrics
from archcheck._builder_tuples import positional_results
from archcheck._index import Index
from archcheck._reach import reach
from archcheck._syntax import definitions, name_of
from archcheck.constants import DICTATED_RESULTS, MAX_OUT
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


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
    measured = [
        (
            node,
            name,
            method,
            {index.owner(index.resolve(ref)) for _, ref in index.uses(module, node)}
            - {"", module.name},
        )
        for node, name, method in definitions(module.tree)
    ]
    # A class stands for its body and every method, so its origins are those of all of them.
    direct: dict[str, set[str]] = {}
    for _, name, _, owners in measured:
        direct.setdefault(name, set()).update(owners)
    helpers = reach(module)
    for node, name, method, owners in measured:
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
        # Moving a constructor into a helper of this module keeps its origin on the builder.
        expanded = owners.union(*(direct[helper] for helper in helpers[name]))
        behind = ", ".join(sorted(expanded - owners)) or "none"
        reached = f"`{name}` reaches {len(expanded)} modules, {len(owners)} of them in its own body"
        findings = [
            Violation(
                path=str(module.path),
                line=node.lineno,
                rule=metric,
                symbol=name,
                value=count,
                message=note,
            )
            for metric, count, note in (
                (Rule.BUILDER_INPUTS, width, ""),
                (Rule.BUILDER_ORIGINS, len(expanded), f"{reached}. Only through helpers: {behind}"),
            )
            if count > MAX_OUT and not (cli and metric == Rule.BUILDER_INPUTS)
        ]
        qualified = f"{module.name}.{name}"
        findings.extend(
            Violation(path=str(module.path), line=line, rule=Rule.BUILDER_TUPLE, symbol=name)
            for line in positional_results(node, module, index)
            if qualified not in DICTATED_RESULTS
        )
        yield (
            qualified,
            BuilderMetrics(inputs=width, origins=sorted(owners), expanded_origins=sorted(expanded)),
            findings,
        )
