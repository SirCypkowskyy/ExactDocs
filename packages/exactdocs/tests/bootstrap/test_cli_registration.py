"""The order Cyclopts uses in diagnostics is part of the CLI contract."""

import asyncio
import inspect
import os
import re
import sys

import pytest
from cyclopts import App
from cyclopts.command_spec import CommandSpec
from rich.text import Text

from exactdocs.bootstrap.cli.commands import app


def test_registration_order() -> None:
    assert list(app) == [
        "--help",
        "-h",
        "--version",
        "admin",
        "user",
        "serve",
        "login",
        "logout",
        "add",
        "libraries",
        "library",
        "docs",
        "version",
        "sync",
        "remove",
        "jobs",
        "sources",
        "token",
        "config",
        "skill",
        "reindex",
        "index",
        "ai",
        "models",
        "backup",
        "restore",
        "move-to-postgresql",
    ]
    assert list(app["admin"]) == ["--help", "-h", "--version", "create", "reset-password"]
    assert list(app["user"]) == [
        "--help",
        "-h",
        "--version",
        "create",
        "disable",
        "enable",
        "reset-password",
    ]
    assert list(app["version"]) == ["--help", "-h", "--version", "add"]
    assert list(app["jobs"]) == ["--help", "-h", "--version", "cancel"]
    assert list(app["sources"]) == ["--help", "-h", "--version", "plan", "apply", "export"]
    assert list(app["token"]) == ["--help", "-h", "--version", "create", "list", "revoke"]
    assert list(app["index"]) == ["--help", "-h", "--version", "check", "rebuild"]
    assert list(app["ai"]) == ["--help", "-h", "--version", "check", "estimate", "modes"]
    assert list(app["ai"]["modes"]) == ["--help", "-h", "--version", "list", "allow", "reset"]
    assert list(app["models"]) == ["--help", "-h", "--version", "pull"]


def test_unknown_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        app(["bogus"])
    assert error.value.code == 2
    message = " ".join(Text.from_ansi(capsys.readouterr().err).plain.replace("│", "").split())
    assert (
        'Unknown command "bogus". Available commands: admin, user, serve, login, logout, '
        "add, libraries, library, ..." in message
    )


def test_lazy_help_matches_handler_descriptions() -> None:
    def check(group: App) -> None:
        for name, spec in group._commands.items():  # ruff: ignore[private-member-access]
            if name.startswith("-"):
                continue
            if isinstance(spec, CommandSpec):
                handler = group[name].default_command
                doc = inspect.getdoc(handler)
                assert doc
                assert spec.help == re.split(r"\n\n(?:Args|Raises|Returns):", doc)[0], (
                    spec.import_path
                )
            else:
                check(spec)

    check(app)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "admin",
        "user",
        "version",
        "jobs",
        "sources",
        "token",
        "index",
        "ai",
        "ai modes",
        "models",
    ],
)
@pytest.mark.parametrize("flag", ["--help", "-h"])
async def test_fresh_listing_describes_every_command(path: str, flag: str) -> None:
    group = app
    for part in path.split():
        group = group[part]
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "exactdocs",
        *path.split(),
        flag,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "COLUMNS": "100", "NO_COLOR": "1"},
    )
    try:
        async with asyncio.timeout(90):
            stdout, stderr = await process.communicate()
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    assert process.returncode == 0, stderr.decode()
    output = Text.from_ansi(stdout.decode()).plain
    rows = [line.strip("│ ").split(maxsplit=1) for line in output.splitlines()]
    for name in group:
        if not name.startswith("-"):
            assert any(len(row) == 2 and row[0] == name for row in rows), (
                path,
                name,
                output,
            )
