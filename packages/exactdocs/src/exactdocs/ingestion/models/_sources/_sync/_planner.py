"""Which tags a scheduled check imports and which versions it removes, by version order."""

from collections.abc import Collection, Sequence
from operator import itemgetter

from exactdocs.ingestion.constants._models import _NUMERIC_REF, _ORDER_WIDTH
from exactdocs.ingestion.kinds import RefKind, VersionOrigin
from exactdocs.ingestion.models._sources._git._refs import ResolvedRef
from exactdocs.ingestion.models._sources._sync._triggers import AutoImportPlan, AutoSync
from exactdocs.ingestion.models._sources._versions import ImportedRef


def _numbers(ref: str) -> tuple[int, ...] | None:
    """Read the numbers of a numeric ref (``v1.4.0`` -> ``(1, 4, 0)``).

    Args:
        ref: A ref.

    Returns:
        The numbers, or None for a ref without a version order.
    """
    match = _NUMERIC_REF.fullmatch(ref)
    return tuple(map(int, match[1].split("."))) if match else None


def _precedes(older: tuple[int, ...], newer: tuple[int, ...]) -> bool:
    """Tell whether ``older`` is a lower version; ``1.4`` and ``1.4.0`` are the same one.

    Args:
        older: A version's numbers.
        newer: Another version's numbers.

    Returns:
        True when ``older`` comes before ``newer``.
    """
    width = max(len(older), len(newer))
    return older + (0,) * (width - len(older)) < newer + (0,) * (width - len(newer))


def previous_version(ref: str, imported: Sequence[ImportedRef]) -> ImportedRef | None:
    """Pick the version whose commit renames are detected against when ``ref`` is imported.

    A numeric ref (``v1.4.0``, ``2.1``) is compared with the highest lower numeric tag, never
    with itself, so a re-sync of it gives the same map. A ref without an order (a branch, a
    commit) is compared with what it served before, if it was imported; ``None`` otherwise.
    Pre-releases and other names have no order and get ``None`` as well.

    Args:
        ref: The ref being imported.
        imported: The library's versions.

    Returns:
        The version to compare with, or ``None``.
    """
    wanted = _numbers(ref)
    if wanted is None:
        return next((v for v in imported if v.ref == ref), None)
    older = [
        (number, v)
        for v in imported
        if v.kind is RefKind.TAG and (number := _numbers(v.ref)) is not None
        if _precedes(number, wanted)
    ]
    return max(older, key=itemgetter(0))[1] if older else None


def is_unordered(ref: str) -> bool:
    """Tell whether renames of ``ref`` build up over its syncs (it has no place in an order).

    Args:
        ref: A ref.

    Returns:
        True for a ref without a version order.
    """
    return _numbers(ref) is None


def _order(ref: str) -> tuple[tuple[int, ...], str]:
    """Rank a numeric ref: ``1.4`` equals ``1.4.0``, and the name breaks a tie.

    Args:
        ref: A ref.

    Returns:
        The sort key.
    """
    numbers = _numbers(ref) or ()
    padded = numbers + (0,) * (_ORDER_WIDTH - len(numbers)) if numbers else ()
    return padded, ref


def plan_auto_imports(
    auto_sync: AutoSync,
    tips: Sequence[ResolvedRef],
    versions: Sequence[ImportedRef],
    *,
    failed: Collection[tuple[str, str]] = (),
) -> AutoImportPlan:
    """Pick the tags to import and the ``auto`` versions to remove (pure).

    Imports: the matching tags that are not versions yet and are among the newest ``keep_last``
    of (those tags plus the ``auto`` versions). Removals: the ``auto`` versions outside the
    newest ``keep_last`` *versions*, so an old one goes only at the first check after its
    replacement is imported (a failed import never leaves the library short). A tag without a
    version order (a pre-release, a name) is never imported; a ``manual`` version and the
    pinned default version are never removed and do not count. ``failed`` holds the (tag,
    commit) pairs whose last import failed for good: they are not tried again until the tag
    moves.

    Args:
        auto_sync: The library's schedule.
        tips: The refs the remote advertises.
        versions: The library's versions.
        failed: The (tag, commit) pairs whose last import failed for good.

    Returns:
        The imports, oldest first, and the removals.
    """
    if auto_sync.tag_pattern is None:
        return AutoImportPlan()
    have = {v.ref for v in versions}
    new = {
        tip.name: tip
        for tip in tips
        if tip.kind is RefKind.TAG
        and tip.name not in have
        and auto_sync.matches(tip.name)
        and _numbers(tip.name) is not None
        and (tip.name, tip.commit_sha) not in failed
    }
    autos = sorted(
        (
            v.ref
            for v in versions
            if v.origin is VersionOrigin.AUTO
            and not v.pinned
            and v.kind is RefKind.TAG
            and _numbers(v.ref) is not None
        ),
        key=_order,
        reverse=True,
    )
    ranked = sorted({*new, *autos}, key=_order, reverse=True)
    wanted = set(ranked[: auto_sync.keep_last])
    return AutoImportPlan(
        imports=tuple(new[name] for name in reversed(ranked) if name in wanted and name in new),
        removals=tuple(reversed(autos[auto_sync.keep_last :])),
    )
