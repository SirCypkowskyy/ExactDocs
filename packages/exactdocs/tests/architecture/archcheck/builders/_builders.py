"""Builder width and resolved collaborators, direct and through local helpers."""

import ast
from collections.abc import Iterator
from weakref import WeakKeyDictionary

from archcheck.builders._metrics import BuilderMetrics
from archcheck.builders._reach import reach
from archcheck.builders._records import Records, field_reads
from archcheck.builders._tuples import positional_results
from archcheck.constants import DICTATED_RESULTS, MAX_OUT
from archcheck.rules import Rule
from archcheck.source import Index, Module, Violation, definitions, name_of

_RECORDS: WeakKeyDictionary[Index, Records] = WeakKeyDictionary()
"""The record classes read for each workspace index, kept while the index lives."""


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
    measured = list(_measured(module, index))
    # A class stands for its body and every method, so its origins are those of all of them.
    direct: dict[str, set[str]] = {}
    for _, name, _, owners, _ in measured:
        direct.setdefault(name, set()).update(owners)
    helpers = reach(module)
    for node, name, method, owners, through in measured:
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
        if width > MAX_OUT and not cli:
            cli = _lazy_command(index, f"{module.name}:{name}")
        # Moving a constructor into a helper of this module keeps its origin on the builder.
        expanded = owners.union(*(direct[helper] for helper in helpers[name]))
        behind = ", ".join(sorted(expanded - owners)) or "none"
        reached = (
            f"`{name}` reaches {len(expanded)} modules, {len(owners)} of them in its own body"
            f" ({len(through)} only through record fields)"
        )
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
            BuilderMetrics(
                inputs=width,
                origins=sorted(owners),
                expanded_origins=sorted(expanded),
                field_origins=sorted(through),
            ),
            findings,
        )


def _measured(
    module: Module, index: Index
) -> Iterator[
    tuple[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, str, bool, set[str], set[str]]
]:
    """Resolve what each definition of a module names and which record fields it reads.

    Args:
        module: Builder source.
        index: Workspace bindings.

    Yields:
        The definition, its qualified name, whether it is a method, its own origins, and those
        of them that only the record fields it reads bring.
    """
    records = _RECORDS.setdefault(index, Records(index))
    for node, name, method in definitions(module.tree):
        named = {index.owner(index.resolve(ref)) for _, ref in index.uses(module, node)}
        fields = field_reads(records, module, node)
        yield (
            node,
            name,
            method,
            (named | fields) - {"", module.name},
            fields - named - {"", module.name},
        )


def _lazy_command(index: Index, path: str) -> bool:
    """Check only wide signatures for a deferred Cyclopts registration.

    Args:
        index: All modules that may register the handler.
        path: The exact module and function separated by a colon.

    Returns:
        Whether a top-level command call registers this import path.
    """
    return any(
        isinstance(item, ast.Expr)
        and isinstance(item.value, ast.Call)
        and name_of(item.value.func) == "command"
        and bool(item.value.args)
        and isinstance(item.value.args[0], ast.Constant)
        and item.value.args[0].value == path
        for source in index.files.values()
        for item in source.tree.body
    )
