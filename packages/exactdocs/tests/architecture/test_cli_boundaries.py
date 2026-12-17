"""Local commands run without REST. Remote commands cannot reach the server through helpers.

This boundary applies between modules, and the console entry point (``entry.main``) still loads
``Settings`` before dispatch by design (#538).
"""

import ast
from collections import deque
from collections.abc import Iterator

import pytest
from cyclopts import App
from cyclopts.command_spec import CommandSpec

from archcheck.source import Module, by_name, dotted, imports, read_sources
from exactdocs.bootstrap.cli.commands.registry import app
from local_commands import LOCAL_COMMANDS

COMMANDS = "exactdocs.bootstrap.cli.commands"
REMOTE = (f"{COMMANDS}.remote", "exactdocs.bootstrap.cli.client", "exactdocs.bootstrap.cli.library")
LOCAL = (f"{COMMANDS}.local",)
SERVER = (
    f"{COMMANDS}.local",
    "exactdocs.bootstrap.container",
    "exactdocs.bootstrap.settings",
    "exactdocs.bootstrap.storage",
    "sqlalchemy",
    "sqlite3",
)


def _handlers(group: App, prefix: str = "") -> Iterator[tuple[str, str]]:
    """Read lazy registrations directly because indexing an app resolves its handlers."""
    # Recheck the private _commands mapping when upgrading Cyclopts.
    for name, spec in group._commands.items():  # ruff: ignore[private-member-access]
        if name.startswith("-"):
            continue
        command = prefix + name
        if isinstance(spec, CommandSpec):
            yield command, spec.import_path.split(":")[0]
        else:
            assert spec.default_command is None, f"{command} must register a lazy handler"
            yield from _handlers(spec, command + " ")


def test_registered_commands_match_the_local_list() -> None:
    # The root app has no default command, so only named registrations are checked.
    handlers = dict(_handlers(app))
    assert not (missing := LOCAL_COMMANDS - handlers.keys()), f"Unregistered commands: {missing}"
    for command, module in handlers.items():
        side = "local" if command in LOCAL_COMMANDS else "remote"
        assert module.startswith(f"{COMMANDS}.{side}."), (
            f"{command} registered in {module}, expected {side} according to LOCAL_COMMANDS"
        )


def _under(name: str, roots: tuple[str, ...]) -> bool:
    return any(name == root or name.startswith(root + ".") for root in roots)


def _dependencies(module: Module) -> Iterator[str]:
    """Include package initializers and imports inside functions."""
    if "." in module.name:
        yield module.name.rpartition(".")[0]
    for node in ast.walk(module.tree):
        for _, binding, source in imports(module, node):
            yield binding
            yield source
        # Only literal module names count. Aliases, variables, name= and relative names pass.
        if (
            isinstance(node, ast.Call)
            and dotted(node.func) in {"import_module", "importlib.import_module", "__import__"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            yield node.args[0].value


@pytest.mark.parametrize(
    ("roots", "forbidden"), [(REMOTE, SERVER), (LOCAL, REMOTE)], ids=["remote", "local"]
)
def test_cli_import_boundaries(roots: tuple[str, ...], forbidden: tuple[str, ...]) -> None:
    """Follow imports from both sides and show the shortest forbidden chain."""
    modules = by_name(read_sources())
    pending: deque[tuple[str, ...]] = deque((name,) for name in modules if _under(name, roots))
    assert pending
    seen = set()
    while pending:
        chain = pending.popleft()
        name = chain[-1]
        if name in seen:
            continue
        seen.add(name)
        for target in _dependencies(modules[name]):
            assert not _under(target, forbidden), " -> ".join((*chain, target))
            if target in modules and target not in seen:
                pending.append((*chain, target))
