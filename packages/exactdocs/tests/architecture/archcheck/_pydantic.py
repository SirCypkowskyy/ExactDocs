"""Resolve inherited Pydantic configuration across modules."""

import ast

from archcheck._syntax import _name
from archcheck.constants import MODEL_BASES
from archcheck.models import Module


def _sets_attribute_docstrings(node: ast.ClassDef) -> bool:
    """Tell whether a pydantic model's own ``model_config`` sets ``use_attribute_docstrings``.

    Args:
        node: The class definition.

    Returns:
        True when ``model_config = ConfigDict(..., use_attribute_docstrings=True)`` is in the body.
    """
    for statement in node.body:
        match statement:
            case ast.Assign(targets=[ast.Name(id="model_config")], value=ast.Call() as config) | (
                ast.AnnAssign(target=ast.Name(id="model_config"), value=ast.Call() as config)
            ):
                return any(
                    keyword.arg == "use_attribute_docstrings"
                    and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value is True
                    for keyword in config.keywords
                )
    return False


type _ClassKey = tuple[str, str]
"""A class by module import name and class name."""


def _index(
    modules: list[Module],
) -> tuple[dict[_ClassKey, ast.ClassDef], dict[_ClassKey, _ClassKey]]:
    """Index the classes of a code base and the names its modules import.

    Args:
        modules: Every parsed module of the code base.

    Returns:
        Every class by key, and every ``from x import y [as z]`` as ``(module, z) -> (x, y)``.
    """
    classes: dict[_ClassKey, ast.ClassDef] = {}
    imported: dict[_ClassKey, _ClassKey] = {}
    for module in modules:
        name = module.name
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ClassDef):
                classes.setdefault((name, node.name), node)
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                for alias in node.names:
                    imported[name, alias.asname or alias.name] = (node.module, alias.name)
    return classes, imported


def _resolve(
    key: _ClassKey, classes: dict[_ClassKey, ast.ClassDef], imported: dict[_ClassKey, _ClassKey]
) -> _ClassKey:
    """Follow imports (and re-exports) to where a name is defined.

    Args:
        key: A name as seen from a module.
        classes: Every class of the code base.
        imported: Every imported name of the code base.

    Returns:
        The key of the defining module, or the last key reached when it is not a known class.
    """
    seen = set()
    while key in imported and key not in classes and key not in seen:
        seen.add(key)
        key = imported[key]
    return key


def _models(modules: list[Module]) -> tuple[set[_ClassKey], set[_ClassKey]]:
    """Find the pydantic models of a code base, following bases through imports.

    A base resolves to a class of the same module or to the class an ``import from`` names
    (through re-exports in ``__init__.py``); ``BaseModel``, ``BaseSettings`` and ``RootModel``
    are the roots.

    Args:
        modules: Every parsed module of the code base.

    Returns:
        The models, and those that get ``use_attribute_docstrings`` from their own config or a
        base.
    """
    classes, imported = _index(modules)
    bases = {
        key: [
            (_name(base), _resolve((key[0], _name(base)), classes, imported)) for base in node.bases
        ]
        for key, node in classes.items()
    }
    models: set[_ClassKey] = set()
    configured: set[_ClassKey] = set()
    changed = True
    while changed:
        changed = False
        for key, node in classes.items():
            parents = {target for _, target in bases[key]}
            is_root = any(
                name in MODEL_BASES and target not in classes for name, target in bases[key]
            )
            if key not in models and (is_root or parents & models):
                models.add(key)
                changed = True
            if (
                key in models
                and key not in configured
                and (_sets_attribute_docstrings(node) or parents & configured)
            ):
                configured.add(key)
                changed = True
    return models, configured
