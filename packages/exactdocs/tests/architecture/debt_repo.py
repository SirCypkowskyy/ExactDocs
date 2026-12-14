"""A temporary Git repository with a sharded ledger, for the debt tests."""

import json
from pathlib import Path

from archcheck.constants import DEBT_OWNERS, DEBT_SHARDS
from fixture_repo import git

CATALOG = DEBT_OWNERS["catalog"]


def lines(count):
    """Distinct lines of Python, so Git can tell how much of a file another one keeps."""
    return "".join(f"line_{n} = {n}\n" for n in range(count))


def size(path="a.py", lines=320, at=CATALOG):
    return {
        "path": at + path,
        "rule": "module-size",
        "symbol": "lines",
        "value": lines,
        "line": 301,
    }


def row(path="a.py", excess=20, source="", at=CATALOG):
    origin = f"\t{at}{source}" if source else ""
    return f"{at}{path}\tmodule-size\tlines\t{excess}{origin}\n"


def record(root: Path, catalog="", **shards):
    """Write every shard. Unnamed owners get an empty file."""
    (root / DEBT_SHARDS).mkdir(parents=True, exist_ok=True)
    for owner in DEBT_OWNERS:
        text = shards.get(owner, catalog if owner == "catalog" else "")
        (root / DEBT_SHARDS / f"{owner}.tsv").write_text(text, encoding="utf-8")


def observed(root: Path, *diagnostics, web=()):
    for language, rows in (("python", diagnostics), ("web", web)):
        report = root / f"reports/architecture-{language}.json"
        report.write_text(json.dumps({"diagnostics": list(rows)}), encoding="utf-8")


def commit(root: Path, message: str, *, stage: bool = True) -> str:
    """Commit the whole tree unless the test staged its own change."""
    if stage:
        git("add", ".", cwd=root)
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-m",
        message,
        cwd=root,
    )
    return git("rev-parse", "HEAD", cwd=root)
