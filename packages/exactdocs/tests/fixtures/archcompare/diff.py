"""Exact JSON comparison and one-change approvals."""

import hashlib
import json
from collections.abc import Callable
from difflib import unified_diff
from typing import Any

from archcompare.constants import LINE_WIDTH


def literal(before: Any, after: Any) -> str:
    """Render both values exactly. Approvals hash this form.

    Args:
        before: Base scalar.
        after: Candidate scalar.

    Returns:
        Both literals on one line.
    """
    return f"{before!r} -> {after!r}"


def changed_lines(before: Any, after: Any) -> str:
    """Render text too long for one printed line as a diff, so a cut cannot hide the change.

    Args:
        before: Base scalar.
        after: Candidate scalar.

    Returns:
        Both literals, or the changed lines with one line of context when both are long text.
    """
    text = literal(before, after)
    if not (isinstance(before, str) and isinstance(after, str)):
        return text
    if len(text) <= LINE_WIDTH and "\n" not in before + after:
        return text
    # Each line as a literal with its ending: texts that differ only there still differ here.
    old, new = (
        [repr(line) for line in value.splitlines(keepends=True)] for value in (before, after)
    )
    return "\n".join(["", *unified_diff(old, new, "base", "head", n=1, lineterm="")])


def differences(
    before: Any, after: Any, path: str = "", show: Callable[[Any, Any], str] = literal
) -> list[str]:
    """Describe every changed JSON field, keeping array order and exact scalar types.

    Args:
        before: Base JSON value.
        after: Candidate JSON value.
        path: Field path used in diagnostics.
        show: Renders a changed scalar. Only the default may feed an approval.

    Returns:
        Changed fields including both values and any missing array tails.
    """
    changes: list[str] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(before.keys() | after.keys()):
            field = f"{path}.{key}" if path else key
            if key not in after:
                changes.append(f"{field}: removed {json.dumps(before[key], sort_keys=True)}")
            elif key not in before:
                changes.append(f"{field}: added {json.dumps(after[key], sort_keys=True)}")
            else:
                changes.extend(differences(before[key], after[key], field, show))
    elif isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            shared = min(len(before), len(after))
            changes.append(
                f"{path}: tail {json.dumps(before[shared:], sort_keys=True)}"
                f" -> {json.dumps(after[shared:], sort_keys=True)}"
            )
        for index, (left, right) in enumerate(zip(before, after, strict=False)):
            changes.extend(differences(left, right, f"{path}[{index}]", show))
    elif type(before) is not type(after) or before != after:
        changes.append(f"{path}: {show(before, after)}")
    return changes


def allowance(changes: list[str]) -> dict[str, Any]:
    """Describe the exact observed differences without copying application data into Git.

    Args:
        changes: Complete, ordered output of differences.

    Returns:
        A template requiring the author to supply a reason.
    """
    return {
        "reason": "",
        "fields": [change.partition(": ")[0] for change in changes],
        "sha256": hashlib.sha256(json.dumps(changes).encode()).hexdigest(),
    }


def permits(changes: list[str], previous: object, current: object) -> bool:
    """An unchanged approval cannot authorize a future change.

    Args:
        changes: Observed differences.
        previous: Base declaration, if present.
        current: Declaration in the candidate revision.

    Returns:
        Whether every change is accounted for.
    """
    if not changes:
        return current is None or previous == current
    if not isinstance(current, dict) or previous == current:
        return False
    reason = current.get("reason")
    return (
        isinstance(reason, str)
        and bool(reason.strip())
        and current
        == {
            **allowance(changes),
            "reason": reason,
        }
    )
