"""Apply the convention rules to each parsed module."""

from archcheck._bindings import check as bindings
from archcheck._context import Context
from archcheck._fields import check as fields
from archcheck._flags import check as flags
from archcheck._functions import check as functions
from archcheck._model_index import resolve_models
from archcheck._pydantic import check as pydantic
from archcheck.diagnostic import Violation
from archcheck.module import Module


def check(modules: list[Module]) -> list[Violation]:
    """Run every rule over a code base.

    Args:
        modules: Parsed modules whose model bases can refer to each other.

    Returns:
        All violations in path, line and rule order.
    """
    rules = (bindings, functions, flags, fields, pydantic)
    models, configured = resolve_models(modules)
    found: list[Violation] = []
    for module in modules:
        name = module.name
        context = Context.resolve(
            module,
            {symbol for owner, symbol in models if owner == name},
            {symbol for owner, symbol in configured if owner == name},
        )
        for rule in rules:
            found.extend(rule(module, context))
    return sorted(found, key=lambda v: (v.path, v.line, v.rule))
