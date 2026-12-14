from pathlib import Path

import pytest

from archcheck.constants import CHECKER
from debt_repo import CATALOG, commit, record, row
from fixture_repo import git


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """One recorded size finding in the catalog shard, committed as the base.

    The job summary is unset, so a check under test never writes to the job that runs it.
    """
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    (tmp_path / "reports").mkdir()
    (tmp_path / ".gitignore").write_text("reports/\n", encoding="utf-8")
    record(tmp_path, row())
    (tmp_path / CHECKER).touch()
    (tmp_path / CATALOG / "a").mkdir(parents=True)
    (tmp_path / CATALOG / "a.py").touch()
    (tmp_path / CATALOG / "a/existing.py").touch()
    git("init", cwd=tmp_path)
    return tmp_path, commit(tmp_path, "base")
