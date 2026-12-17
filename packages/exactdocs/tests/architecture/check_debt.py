"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import io
import json
import os
import sys
import tarfile
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from archcheck import Module, Violation, constants, parse, read_sources
from archcheck.constants import (
    ADOPTABLE_RULES,
    ADOPTED,
    CANDIDATE,
    CHECKER,
    DEBT,
    DEBT_SHARDS,
    PACKAGES,
    PINNED_DEBT_LIMITS,
)
from archcheck.debt import (
    Entries,
    Transfers,
    check_changes,
    check_snapshot,
    delta,
    join,
    measure,
    parse_ledger,
    render,
    source,
    split,
)
from archcheck.docstrings import lost_docstrings
from archcheck.report import analyze
from archcheck.rules import Rule
from debt_renames import follow_renames, renames, unpaired
from local_git import git


def ledger(
    names: Collection[str], read: Callable[[str], str], *, flat: bool
) -> tuple[Entries, Transfers]:
    """Read the shards among the given repository paths, or the flat file of an older base."""
    folder = f"{DEBT_SHARDS.as_posix()}/"
    shards = {n.removeprefix(folder): read(n) for n in names if n.startswith(folder)}
    if DEBT.as_posix() not in names:
        return join(shards)
    if shards or not flat:
        message = f"unexpected flat ledger {DEBT}"
        raise ValueError(message)
    return parse_ledger(read(DEBT.as_posix()))


def adopted(
    root: Path,
    existing: set[str],
    before: Entries,
    show: Callable[[str], str],
    moved: dict[str, str],
    found: Entries,
) -> Entries:
    """Stand in for a base that predates a rule with the rows reviewed when it was added.

    ``adopted/<rule>.tsv`` holds those rows. For each list the base lacks, the ratchet treats
    its rows like recorded debt: each can shrink or go, none can grow and no other row of the
    rule can appear. The file is named after the rule, so renaming the module that implements
    it changes nothing. A list for a rule outside ``ADOPTABLE_RULES``, or for one the base
    ledger already records, is refused: it would admit new debt under an old rule.

    A list the base already has admits nothing, and it is still read: no row may be added to
    it or raised, because a later base without the file takes it as reviewed. The base's list
    is read at the paths in ``moved``, so a row that follows its renamed module is the same
    row. A list can be deleted only together with its rule's name, so bringing it back takes
    a visible change. A row the change's own checker finds in the base tree (``found``, see
    ``remeasured``) may be added too: it is debt the base already had, at its current path.
    """
    recorded = {rule for _, rule, _ in before}
    reviewed: Entries = {}
    lists = {file.stem: file for file in sorted((root / ADOPTED).glob("*.tsv"))}
    for rule in sorted(ADOPTABLE_RULES - lists.keys()):
        if (gone := (ADOPTED / f"{rule}.tsv").as_posix()) in existing:
            message = f"{gone} is deleted: remove {rule} from ADOPTABLE_RULES in the same change"
            raise ValueError(message)
    for rule, file in lists.items():
        name = file.relative_to(root).as_posix()
        if name not in existing and (rule not in ADOPTABLE_RULES or rule in recorded):
            message = f"{name} adopts a rule the base already enforces"
            raise ValueError(message)
        rows, origins = parse_ledger(file.read_bytes().decode())
        if origins or {listed for _, listed, _ in rows} - {rule}:
            message = f"{name} lists only {rule} rows, without transfers"
            raise ValueError(message)
        if name not in existing:
            reviewed |= rows
            continue
        listed, _ = follow_renames(parse_ledger(show(name))[0], {}, moved)
        seen, _ = follow_renames(found, {}, moved)
        for key, value in rows.items():
            if value > max(listed.get(key, 0), seen.get(key, 0)):
                message = f"{name} raises {key} above the list in the base"
                raise ValueError(message)
    return reviewed


def remeasured(root: Path, sha: str, before: Entries) -> Entries:
    """Measure the base tree with the change's own checker when the change edits that checker.

    A checker that reports more than the base's checker did (#932) finds debt the base tree
    already had. Those findings are not new. Each one of a rule the base ledger records is
    added to ``before`` and printed, so it counts like a row that ledger has. The others are
    returned for ``adopted``. Only the Python checker in ``archcheck/`` is compared. Without
    an edit to it the base ledger already equals what it would find, so nothing is measured.
    """
    checker = CHECKER.with_name("archcheck").as_posix()
    if not git(root, "diff", "--name-only", sha, "--", checker).strip():
        return {}
    with TemporaryDirectory() as tmp:
        with tarfile.open(
            fileobj=io.BytesIO(git(root, "archive", sha, "--", PACKAGES.name))
        ) as tree:
            tree.extractall(tmp, filter="data")
        modules = read_sources(Path(tmp) / PACKAGES.name, exclude=frozenset())
    found = measure(analyze(modules).diagnostics)
    recorded = {rule for _, rule, _ in before}
    hidden = {k: v for k, v in found.items() if k[1] in recorded and v > before.get(k, 0)}
    before |= hidden
    if hidden:
        sys.stdout.write(
            f"The changed checker finds {len(hidden)} rows in the base tree that its ledger "
            f"lacks. They count as base debt:\n{render(hidden, {})}"
        )
    return found


def split_packages(
    before: Entries, previous: Transfers, transfers: Transfers, existing: set[str]
) -> dict[str, str]:
    """Each path the change splits, with the directory its pieces may fill.

    A path the change names in a fifth field is split into its own package. A leftover of an
    earlier split (``models/_unsplit.py`` for ``models.py``, see ``source``) is split into its
    directory when a new row of the change takes one of its rows. A leftover nobody takes
    from can be renamed whole.
    """
    splits = {path: PurePosixPath(path).with_suffix("").as_posix() for path in transfers.values()}
    for key, origin in transfers.items():
        if (
            key not in before
            and (held := source(key, origin, before, previous, existing))[0] != origin
        ):
            splits[held[0]] = PurePosixPath(held[0]).parent.as_posix()
    return splits


def _is_source(name: str) -> bool:
    """Tell a Python file under ``packages/<package>/src`` from tests, evals and data."""
    path = PurePosixPath(name)
    return path.suffix == ".py" and path.parts[2:3] == ("src",)


@dataclass(frozen=True, slots=True)
class Changed:
    """Both sides of the sources a change touched."""

    before: list[Module]
    """Base text of each modified, renamed or deleted source."""
    after: list[Module]
    """Head text of each modified, renamed or added source."""
    renamed: dict[str, str]
    """Head path by base path, for the renames Git detected."""


def changed_sources(root: Path, sha: str) -> Changed:
    """Parse both sides of each source the change touched, from one diff against the merge base.

    The merge base keeps a docstring that the base branch added since out of the comparison.
    The head side is the working tree, like the reports.
    """
    start = git(root, "merge-base", sha, "HEAD").decode().strip()
    names = git(root, "diff", "--name-status", "-M", "-z", start, "--", "packages")
    fields = names.decode().split("\0")
    change = Changed([], [], {})
    while len(fields) > 1:
        status, old, *fields = fields
        new = fields.pop(0) if status.startswith("R") else old
        if status[0] in "MTRD" and _is_source(old):
            text = git(root, "show", f"{start}:{old}").decode()
            change.before.append(parse(PurePosixPath(old), text))
        if status[0] in "MTRA" and _is_source(new):
            change.after.append(parse(PurePosixPath(new), (root / new).read_bytes().decode()))
        if status.startswith("R"):
            change.renamed[old] = new
    return change


def docstring_findings(root: Path, sha: str) -> list[str]:
    """Print every docstring finding and return the ones that fail the job.

    On GitHub each finding is also an annotation on its file, and the ones that pass are
    appended to the job summary, because nobody opens the log of a green job.
    """
    change = changed_sources(root, sha)
    docs = lost_docstrings(change.before, change.after, change.renamed)
    sys.stdout.write("".join(f"{item}\n" for item in docs))
    removed = [item for item in docs if item.rule == Rule.DOCSTRING_REMOVED]
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        for item in docs:
            level = "error" if item in removed else "warning"
            text = str(item.message or item.rule).replace("%", "%25").replace("\n", "%0A")
            sys.stdout.write(f"::{level} file={item.path},line={item.line}::{text}\n")
        shown = [f"`{item.path}:{item.line}`\n\n```diff\n{item.message}\n```\n" for item in docs]
        if shown := [row for row, item in zip(shown, docs, strict=True) if item not in removed]:
            with Path(summary).open("a", encoding="utf-8") as file:
                file.write("### Docstrings that lost text\n\n" + "\n".join(shown))
    return [str(item) for item in removed]


def verify(root: Path, base: str | None) -> None:
    """Check the ledger and the docstrings, and report both before failing on either."""
    removed = []
    if base and base.strip():
        removed = docstring_findings(root, commit_of(root, base))
    check_ledger(root, base)
    if removed:
        message = f"{len(removed)} docstrings removed since the merge base:\n" + "\n".join(removed)
        raise ValueError(message)


def commit_of(root: Path, base: str) -> str:
    """Resolve a revision to a commit without letting it be read as an option."""
    sha = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    return sha.decode().strip()


def check_ledger(root: Path, base: str | None) -> None:
    if (
        PINNED_DEBT_LIMITS["module-size"] != constants.MAX_LINES
        or constants.DEBT_LIMITS != PINNED_DEBT_LIMITS
    ):
        message = f"Architecture policy requires {PINNED_DEBT_LIMITS}"
        raise ValueError(message)
    findings = []
    for language in ("python", "web"):
        report = root / "reports" / f"architecture-{language}.json"
        data = json.loads(report.read_text(encoding="utf-8"))
        findings.extend(Violation(**row) for row in data["diagnostics"])
    actual = measure(findings)
    present = {
        file.relative_to(root).as_posix()
        for file in (root / DEBT, *(root / DEBT_SHARDS).rglob("*"))
        if file.is_file()
    }
    recorded, transfers = ledger(
        present, lambda name: (root / name).read_bytes().decode(), flat=False
    )
    (root / CANDIDATE).mkdir(exist_ok=True)
    for name, text in split(actual, transfers).items():
        (root / CANDIDATE / name).write_text(text, encoding="utf-8")
    check_snapshot(actual, recorded)
    if base is None:
        return
    if not base.strip():
        message = "Missing base revision"
        raise ValueError(message)
    sha = commit_of(root, base)
    existing = set(git(root, "ls-tree", "-r", "-z", "--name-only", sha).decode().split("\0"))
    if CHECKER.as_posix() not in existing:
        sys.stdout.write(f"No checker at {sha}. Verified the initial {len(actual)} findings.\n")
        return

    def show(name: str) -> str:
        return git(root, "show", f"{sha}:{name}").decode()

    before, previous = ledger(existing, show, flat=True)
    found = remeasured(root, sha, before)
    moved = renames(root, sha, split_packages(before, previous, transfers, existing))
    before, previous = follow_renames(before, previous, moved)
    try:
        check_changes(
            adopted(root, existing, before, show, moved, found) | before,
            previous,
            actual,
            transfers,
            existing,
        )
    except ValueError as error:
        message = f"{error}{unpaired(root, before, actual, str(error))}"
        raise ValueError(message) from None
    changed = delta(before, previous, actual, transfers)
    sys.stdout.write(
        "".join(f"{line}\n" for line in changed)
        + f"Compared {len(before)} base findings owing {sum(before.values())} at {sha} "
        f"with {len(actual)} owing {sum(actual.values())} now. {len(changed)} rows changed.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Base revision. Omit only for an offline snapshot check.")
    args = parser.parse_args()
    try:
        verify(Path.cwd(), args.base)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.stderr.write(f"{exc}\nReview {CANDIDATE}/ against {DEBT_SHARDS}/.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
