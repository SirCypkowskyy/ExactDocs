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
from archcheck.constants import CHECKER, PACKAGES, STORED_TYPE_LISTS, STORED_TYPES
from archcheck.debt import Entries, measure, render
from local_git import git

ARCHCHECK = CHECKER.with_name("archcheck")
REPORT = CHECKER.with_name("report_modules.py")


def admitted(root: Path, sha: str, existing: set[str]) -> Entries:
    """Excess the change's checker finds in the base tree beyond what the base's checker finds.

    Both checkers run on the same extract of the base tree: its sources, the stored step type
    lists and ``web/scripts/constants.json``, so only the checker differs. A finding both
    report is not admitted, even when the base ledger lacks it. Nothing is measured unless the
    change edits ``archcheck/`` or ``report_modules.py``; ``archcheck/debt.py`` reports nothing.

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
    debt = (ARCHCHECK / "debt.py").as_posix()
    edited = git(root, "diff", "--name-only", sha, "--", checker, REPORT.as_posix(), f":!{debt}")
    if not edited.strip():
        return {}
    lists = STORED_TYPES.relative_to(PACKAGES.parent).as_posix()
    stored = [
        n for n in existing for p in STORED_TYPE_LISTS if PurePosixPath(n).match(f"{lists}/{p}")
    ]
    sources = {"/".join(name.split("/")[:3]) for name in existing if _source(name)}
    paths = [
        *sorted(sources),
        CHECKER.parent.as_posix(),
        *sorted(stored),
        "web/scripts/constants.json",
    ]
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
    return {
        key: value - base.get(key, 0) for key, value in head.items() if value > base.get(key, 0)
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


def _source(name: str) -> bool:
    """Tell a Python file under ``packages/<package>/src`` from tests, evals and data.

    Args:
        name: Repository path.

    Returns:
        Whether a checker reads it as a source.
    """
    path = PurePosixPath(name)
    return path.suffix == ".py" and path.parts[2:3] == ("src",)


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
