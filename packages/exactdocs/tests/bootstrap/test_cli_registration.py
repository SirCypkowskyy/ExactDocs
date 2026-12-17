"""The order Cyclopts uses in diagnostics is part of the CLI contract."""

import pytest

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
    message = " ".join(capsys.readouterr().err.replace("│", "").split())
    assert (
        'Unknown command "bogus". Available commands: admin, user, serve, login, logout, '
        "add, libraries, library, ..." in message
    )
