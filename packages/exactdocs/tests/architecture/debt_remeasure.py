"""Find what a changed checker reports in the base tree that the base's own checker does not."""

import io
import json
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # run both checkers' reports
import sys
import tarfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from archcheck import Violation
from archcheck.constants import ADOPTED, CHECKER
from archcheck.debt import render
from archcheck.debt_measure import Entries, measure
from local_git import git

ARCHCHECK = CHECKER.with_name("archcheck")
REPORT = CHECKER.with_name("report_modules.py")


def admitted(root: Path, sha: str, existing: set[str]) -> Entries:
    """Excess the change's checker finds in the base tree beyond what the base's checker finds.

    Both checkers run on the same extract of the base tree: every ``packages/*/src`` and
    ``packages/*/tests`` directory and ``web/scripts/constants.json``. The base's checker
    finds its stored step type lists wherever its own settings put them, and the changed
    checker reads the same base copies, so only the checker differs. The changed checker is
    ``archcheck/`` and ``report_modules.py``; nothing else of the change is copied in, so it
    may import nothing else. A finding both report is not admitted, even when the base ledger
    lacks it. Nothing is measured unless the change edits ``archcheck/`` or
    ``report_modules.py``.

    A rule the base has no ``adopted/`` list for and none of whose findings the base's own
    checker reports admits nothing (#975). Such a base predates the rule, as ``main`` does
    until the release that brings it, so the bound is the change's list for the rule
    (``check_debt.adopted``), or nothing when the change has none: develop may have deleted
    it before the release.

    Args:
        root: Repository with the change in its working tree.
        sha: Base commit.
        existing: Paths in the base tree.

    Returns:
        The extra excess per base path, rule and symbol.

    Raises:
        ValueError: Either checker could not measure the base tree.
    """
    checker = ARCHCHECK.as_posix()
    if not git(root, "diff", "--name-only", sha, "--", checker, REPORT.as_posix()).strip():
        return {}
    trees = {"/".join(PurePosixPath(name).parts[:3]) for name in existing if _package(name)}
    paths = [*sorted(trees), "web/scripts/constants.json"]
    with TemporaryDirectory() as folder:
        tree = Path(folder)
        try:
            data = git(root, "archive", sha, "--", *paths)
        except RuntimeError as error:
            message = f"Could not extract the base at {sha} to measure it: {error}"
            raise ValueError(message) from None
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(tree, filter="data")
        base = _measure(tree, sha, "its own checker")
        shutil.rmtree(tree / checker)
        shutil.copytree(
            root / checker, tree / checker, ignore=shutil.ignore_patterns("__pycache__")
        )
        shutil.copy2(root / REPORT, tree / REPORT)
        head = _measure(tree, sha, "the changed checker")
    listed = {
        path.stem
        for path in map(PurePosixPath, existing)
        if path.parent == PurePosixPath(ADOPTED.as_posix()) and path.suffix == ".tsv"
    }
    known = listed | {rule for _, rule, _ in base}
    return {
        key: value - base.get(key, 0)
        for key, value in head.items()
        if value > base.get(key, 0) and key[1] in known
    }


def announce(rows: Entries) -> None:
    """Print the admitted rows and add them to the job summary, since a green job goes unread.

    Args:
        rows: Excess admitted as base debt.
    """
    if not rows:
        return
    text = (
        f"The changed checker finds {len(rows)} rows in the base tree that the base's own "
        f"checker does not. They count as base debt:\n{render(rows, {})}"
    )
    sys.stdout.write(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"### Base debt a changed checker found\n\n```\n{text}```\n")


def _package(name: str) -> bool:
    """Tell a file under ``packages/<package>/src`` or ``packages/<package>/tests``.

    Args:
        name: Repository path.

    Returns:
        Whether the base extract needs it: sources, the checker and the lists it reads.
    """
    parts = PurePosixPath(name).parts
    return parts[:1] == ("packages",) and parts[2:3] in {("src",), ("tests",)}


def _measure(tree: Path, sha: str, which: str) -> Entries:
    """Run the report of the checker in ``tree`` on the sources in ``tree``.

    Args:
        tree: Extract of the base tree, with the checker to run in place.
        sha: Base commit, for the error message.
        which: Which checker this is, for the error message.

    Returns:
        Measured excess, from the Python report only.

    Raises:
        ValueError: The report failed or wrote nothing readable.
    """
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # no shell
        [sys.executable, REPORT.as_posix()], cwd=tree, capture_output=True, check=False
    )
    report = tree / "reports" / "architecture-python.json"
    if result.returncode or not report.is_file():
        message = f"Could not measure the base at {sha} with {which}:\n{result.stderr.decode()}"
        raise ValueError(message)
    rows = json.loads(report.read_text(encoding="utf-8"))["diagnostics"]
    fields = Violation.__dataclass_fields__.keys()
    return measure(Violation(**{k: v for k, v in row.items() if k in fields}) for row in rows)
