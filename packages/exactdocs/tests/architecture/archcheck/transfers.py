"""Check that a finding moved by a split consumes exactly one base row and owes no more."""

from collections.abc import Collection
from pathlib import PurePosixPath

from archcheck.constants import DEBT_LIMITS, DEBT_OWNERS
from archcheck.debt import Entries, Key, Transfers


def check_changes(
    before: Entries,
    previous: Transfers,
    after: Entries,
    transfers: Transfers,
    existing: set[str],
) -> None:
    """Move a named finding once. Numeric excess must fall and occurrence counts cannot grow.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        after: Current measurements.
        transfers: Origins declared in the change.
        existing: Paths present in the base tree.

    Raises:
        ValueError: A finding grew, appeared or claimed an invalid transfer.
    """
    retired: set[Key] = set()
    for key, value in after.items():
        if key in before:
            if value > before[key]:
                message = f"debt grew {key}: {before[key]} -> {value}"
                raise ValueError(message)
            if key in transfers and transfers[key] != previous.get(key):
                message = f"unexpected transfer on existing debt {key}"
                raise ValueError(message)
            continue
        if key not in transfers:
            message = f"new debt {key}: {value}"
            raise ValueError(message)
        old = source(key, transfers[key], before, previous, existing)
        if old in retired:
            message = f"invalid transfer {old} -> {key}: another destination claimed this source"
            raise ValueError(message)
        _check_move(old, key, transfers[key], before, after, existing)
        retired.add(old)


def leftover(path: str, origin: str, existing: Collection[str]) -> bool:
    """Tell whether a module took the place of its origin when a split made that a package.

    ``models/_unsplit.py`` is one for ``models.py`` once ``models.py`` is gone: it sits
    directly in ``models/``. A module deeper in that package, or one whose origin still
    exists or names another package, is not.

    Args:
        path: The module a base row is on.
        origin: That row's fifth field.
        existing: Base tree paths.

    Returns:
        Whether rows on ``path`` may move anywhere in the origin's package.
    """
    package = PurePosixPath(origin).with_suffix("")
    return origin not in existing and PurePosixPath(path).parent == package


def source(key: Key, origin: str, before: Entries, previous: Transfers, existing: set[str]) -> Key:
    """Find the base row a transfer consumes.

    That is the row at the declared path. When the base has none there and the declared path
    is the origin a split left behind (see ``leftover``), it is the row of the same rule and
    symbol that a leftover module still holds under that origin. A row moved this way keeps
    the original module as its fifth field, so the same field also finds its source in an
    older base that still has the rows on the original module.

    Args:
        key: The new finding.
        origin: Its fifth field.
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        existing: Base tree paths.

    Returns:
        The source key, or the declared one when nothing else matches.

    Raises:
        ValueError: Two leftover rows match, so the source is ambiguous.
    """
    declared = origin, *key[1:]
    if declared in before:
        return declared
    found = [
        held
        for held in before
        if held[1:] == key[1:]
        and previous.get(held) == origin
        and leftover(held[0], origin, existing)
    ]
    if len(found) > 1:
        message = f"invalid transfer {declared} -> {key}: rows on {found} match"
        raise ValueError(message)
    return found[0] if found else declared


def _check_move(
    old: Key, key: Key, origin: str, before: Entries, after: Entries, existing: set[str]
) -> None:
    """Check that the new finding can consume the retired one.

    Args:
        old: The source with the same rule and symbol.
        key: The new finding.
        origin: The new finding's fifth field. The destination must lie in its package.
        before: Trusted base measurements.
        after: Current measurements.
        existing: Base tree paths.

    Raises:
        ValueError: The move creates debt or leaves the split package or its owner's file.
    """
    path, rule, _ = key
    if old not in before:
        reason = "no source with this rule and symbol"
    elif old in after:
        reason = "source finding still present"
    elif after[key] > before[old]:
        reason = f"excess grew from {before[old]} to {after[key]}"
    elif rule in DEBT_LIMITS and after[key] == before[old]:
        reason = "numeric excess must shrink"
    elif path in existing:
        reason = "destination already existed"
    elif not any(path.startswith(p) and old[0].startswith(p) for p in DEBT_OWNERS.values()):
        reason = "into another owner's file"
    elif not PurePosixPath(path).is_relative_to(PurePosixPath(origin).with_suffix("")):
        reason = "outside the split package"
    else:
        return
    message = f"invalid transfer {old} -> {key}: {reason}"
    raise ValueError(message)
