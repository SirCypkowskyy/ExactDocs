"""Read the sharded ledger at any revision, and keep the fifth fields the release still reads."""

from collections.abc import Callable, Collection
from pathlib import Path

from archcheck.constants import CHECKER, DEBT, DEBT_SHARDS, RELEASE_BRANCH
from archcheck.debt import join, source
from archcheck.debt_measure import Entries, Transfers
from local_git import git


def ledger(
    names: Collection[str], read: Callable[[str], str], *, sha: str | None = None
) -> tuple[Entries, Transfers]:
    """Read the shards among the given repository paths, at head, at the base or on main.

    Main and develop hold only the shards, so a flat ``debt.tsv`` on either side is refused.
    """
    if DEBT.as_posix() in names:
        location = f" at {sha}" if sha else ""
        message = f"unexpected flat ledger {DEBT}{location}"
        raise ValueError(message)
    folder = f"{DEBT_SHARDS.as_posix()}/"
    return join({n.removeprefix(folder): read(n) for n in names if n.startswith(folder)})


def kept_fields(
    root: Path, sha: str, previous: Transfers, after: Entries, transfers: Transfers
) -> None:
    """Refuse dropping a fifth field while ``RELEASE_BRANCH`` still has the row it names (#956).

    A row that keeps its key needs no field against the base, so the comparison alone accepts
    the drop. The release compares the same tree with main, though, and finds the row there
    only through the field while main holds it at the old path or on a leftover of that path.
    Without the field the release reports new debt, and adding it back is refused against
    develop as a transfer on existing debt. So the field stays until main has the row at its
    current key.

    This reads main's ledger at main's own paths, without the renames since. A row whose
    module was renamed whole after main may therefore have to keep its field until the
    release, even though the release would follow the rename. That is what the ADR asks of
    every field anyway. Nothing is checked when the base is main itself, where the comparison
    is the release check, or when the clone has no ``RELEASE_BRANCH``.

    Args:
        root: Repository with the change in its working tree.
        sha: Base commit.
        previous: Fifth fields of the base, at the checked tree's paths.
        after: Current measurements.
        transfers: Fifth fields of the change.

    Raises:
        ValueError: A field main still needs is gone.
    """
    dropped = {key: old for key, old in previous.items() if key in after and key not in transfers}
    if not dropped or not git(root, "for-each-ref", f"refs/remotes/{RELEASE_BRANCH}"):
        return
    main = git(root, "rev-parse", "--verify", f"{RELEASE_BRANCH}^{{commit}}").decode().strip()
    existing = set(git(root, "ls-tree", "-r", "-z", "--name-only", main).decode().split("\0"))
    if main == sha or CHECKER.as_posix() not in existing:
        return

    def show(name: str) -> str:
        return git(root, "show", f"{main}:{name}").decode()

    rows, origins = ledger(existing, show, sha=main)
    for key, origin in sorted(dropped.items()):
        held = source(key, origin, rows, origins, existing)
        if key not in rows and held in rows:
            message = (
                f"fifth field dropped from {key}: {RELEASE_BRANCH} still has {held}. "
                f"Keep {origin} in the fifth field until it has the row at {key[0]}"
            )
            raise ValueError(message)
