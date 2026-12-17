"""Local commands run without REST. Remote commands cannot reach the server through helpers."""

import ast
from collections import deque
from collections.abc import Iterator

from cyclopts import App
from cyclopts.command_spec import CommandSpec

from archcheck.source import by_name, imports, read_sources
from exactdocs.bootstrap.cli.commands.registry import app
from local_commands import LOCAL_COMMANDS

COMMANDS = "exactdocs.bootstrap.cli.commands"
REMOTE = (f"{COMMANDS}.remote", "exactdocs.bootstrap.cli.client", "exactdocs.bootstrap.cli.library")
FORBIDDEN = (
    f"{COMMANDS}.local",
    "exactdocs.bootstrap.container",
    "exactdocs.bootstrap.settings",
    "exactdocs.bootstrap.storage",
    "sqlalchemy",
)


def _handlers(group: App, prefix: str = "") -> Iterator[tuple[str, str]]:
    """Read lazy registrations directly because indexing an app resolves its handlers."""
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
    handlers = dict(_handlers(app))
    assert not (missing := LOCAL_COMMANDS - handlers.keys()), f"Unregistered commands: {missing}"
    for command, module in handlers.items():
        side = "local" if command in LOCAL_COMMANDS else "remote"
        assert module.startswith(f"{COMMANDS}.{side}."), (
            f"{command} registered in {module}, expected {side} according to LOCAL_COMMANDS"
        )


def _under(name: str, roots: tuple[str, ...]) -> bool:
    return any(name == root or name.startswith(root + ".") for root in roots)


def test_remote_imports_cannot_reach_the_server() -> None:
    """Trace imports even inside functions, including relative imports and package exports."""
    modules = by_name(read_sources())
    pending: deque[tuple[str, ...]] = deque((name,) for name in modules if _under(name, REMOTE))
    assert pending
    seen = set()
    while pending:
        chain = pending.popleft()
        name = chain[-1]
        if name in seen:
            continue
        seen.add(name)
        module = modules[name]
        for node in ast.walk(module.tree):
            for _, binding, source in imports(module, node):
                for target in (binding, source):
                    assert not _under(target, FORBIDDEN), " -> ".join((*chain, target))
                    if target in modules and target not in seen:
                        pending.append((*chain, target))
