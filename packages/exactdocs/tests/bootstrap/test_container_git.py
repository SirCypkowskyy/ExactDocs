"""The system ``git`` stands in for the adapters a caller did not hand to ``Container.build``."""

from pathlib import Path
from typing import Any

import pytest

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion.adapters.driven.git_cli import GitCli, MissingGit
from exactdocs.ingestion.adapters.driven.github_app import GitHubAppGit

NAMES = ("remote", "gateway", "renames", "tree", "files")


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What ``Container.build`` hands to ``build_ingestion``, wherever the builder lives."""
    names = Container.build.__func__.__globals__
    build, seen = names["build_ingestion"], {}

    def record(*args: Any, **kwargs: Any) -> Any:
        seen.update({name: kwargs[name] for name in NAMES})
        return build(*args, **kwargs)

    monkeypatch.setitem(names, "build_ingestion", record)
    return seen


def _system(git: object) -> GitCli:
    """The system git behind the GitHub App's reader, which is there before any app is connected."""
    assert isinstance(git, GitHubAppGit)
    assert isinstance(git.git, GitCli)
    return git.git


def test_the_system_git_does_everything_by_default(tmp_path: Path, wired: dict[str, Any]) -> None:
    container = Container.build(Settings(data_dir=tmp_path))

    git = wired["remote"]
    assert all(wired[name] is git for name in NAMES)
    assert _system(git).work_root == tmp_path / "work"
    assert container.work_owner is None  # one process owns the data directory


def test_a_gateway_of_its_own_detects_no_renames(tmp_path: Path, wired: dict[str, Any]) -> None:
    gateway = MissingGit()
    Container.build(Settings(data_dir=tmp_path), gateway=gateway)

    assert wired["gateway"] is gateway
    assert wired["renames"] is None
    assert all(_system(wired[name]) for name in ("remote", "tree", "files"))


def test_no_git_is_looked_for_when_all_three_are_given(
    tmp_path: Path, wired: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GitCli, "locate", lambda **_: pytest.fail("looked for git"))
    given = MissingGit()
    Container.build(Settings(data_dir=tmp_path), remote=given, gateway=given, tree=given)

    assert [wired[name] for name in NAMES] == [given, given, None, given, None]


def test_processes_on_postgresql_have_a_work_folder_each(
    tmp_path: Path, wired: dict[str, Any]
) -> None:
    settings = Settings(
        data_dir=tmp_path,
        database_url="postgresql://nobody@127.0.0.1:1/none",  # building opens no connection
        secret_key="k" * 43,
    )
    first, git = Container.build(settings), wired["remote"]
    second = Container.build(settings)

    assert first.work_owner is not None
    assert first.work_owner.parent == tmp_path / "work"
    assert _system(git).work_root == first.work_owner != second.work_owner
