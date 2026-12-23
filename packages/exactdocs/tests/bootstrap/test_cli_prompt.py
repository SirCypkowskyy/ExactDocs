"""The CLI's questions go to stderr: stdout may be a file or ``--json``."""

import ast
import io
from pathlib import Path

import pytest

from exactdocs.bootstrap.cli import commands
from exactdocs.bootstrap.cli.commands.prompt import ask

HORSE = "correct horse battery staple"
CLI = Path(commands.__file__).parents[1]


def test_a_question_goes_to_stderr_and_the_answer_loses_its_line_ending(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("ada\r\nnext line\n"))

    assert ask("Username: ") == "ada"

    captured = capsys.readouterr()
    assert captured.err == "Username: "
    assert not captured.out


def test_an_empty_line_is_an_answer_and_no_line_is_not(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert not ask("Username: ")
    with pytest.raises(EOFError):
        ask("Username: ")


def test_a_local_command_asks_for_the_username_on_stderr(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(f"ada\n{HORSE}\n"))
    args = ["admin", "create", "--password-stdin"]
    commands.app(args, exit_on_error=False, result_action="return_value")

    captured = capsys.readouterr()
    assert "Username: " in captured.err
    assert "Username: " not in captured.out


def test_no_command_calls_input() -> None:
    callers = [
        str(path.relative_to(CLI))
        for path in sorted(CLI.rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "input"
    ]
    assert not callers, "input() writes its question to stdout: use commands.prompt.ask"
