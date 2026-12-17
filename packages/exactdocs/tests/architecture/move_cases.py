"""Source trees and commits for the move proof's tests."""

from pathlib import Path

from fixture_repo import git
from moveproof import Verdict, prove

SRC = "packages/app/src/app"


def tree(nested: dict[str, str] | None = None, /, **files: str) -> dict[str, str]:
    """Name each module below one package; nested ones come as ``{"pkg/mod": source}``."""
    return {f"{SRC}/{name}.py": source for name, source in {**(nested or {}), **files}.items()}


def found(
    base: dict[str, str], head: dict[str, str], kind: str, renames: dict[str, str] | None = None
) -> list[tuple[str, str]]:
    """Name and detail of every discrepancy of one kind."""
    verdict = prove(base, head, renames or {})
    return [(f.name, f.detail) for f in verdict.discrepancies if f.kind == kind]


def kinds(verdict: Verdict) -> list[tuple[str, str]]:
    return [(finding.kind, finding.name) for finding in verdict.discrepancies]


def commit(root: Path, files: dict[str, str]) -> str:
    for path, source in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(source, encoding="utf-8")
    git("add", "-A", cwd=root)
    git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-m", "x", cwd=root)
    return git("rev-parse", "HEAD", cwd=root)
