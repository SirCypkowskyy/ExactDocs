"""The buckets, groups and totals a report is made of."""

from collections.abc import Iterable, Mapping

from exactdocs.usage.dtos import UsageBucketOut, UsageCountsOut, UsageGroupOut
from exactdocs.usage.models import Operation, Span


def bucket_of(span: Span, counts: Mapping[Operation, int]) -> UsageBucketOut:
    """Report one period's counts.

    Args:
        span: The period.
        counts: Each operation's count.

    Returns:
        The bucket.
    """
    return UsageBucketOut(
        start=span.first,
        end=span.last,
        reads=counts.get(Operation.READ, 0),
        searches=counts.get(Operation.SEARCH, 0),
        answers=counts.get(Operation.ANSWER, 0),
    )


def group_of(
    counts: Mapping[Operation, int],
    *,
    library: str | None = None,
    account_id: str | None = None,
    username: str | None = None,
    token_id: str | None = None,
    others: bool = False,
) -> UsageGroupOut:
    """Report one group's counts.

    Args:
        counts: Each operation's count.
        library: The group's library.
        account_id: The group's person.
        username: That person's username.
        token_id: The group's API token.
        others: Whether it sums everyone not shown by name.

    Returns:
        The group.
    """
    return UsageGroupOut(
        reads=counts.get(Operation.READ, 0),
        searches=counts.get(Operation.SEARCH, 0),
        answers=counts.get(Operation.ANSWER, 0),
        library=library,
        account_id=account_id,
        username=username,
        token_id=token_id,
        others=others,
    )


def total_of(series: Iterable[UsageBucketOut]) -> UsageCountsOut:
    """Add up the buckets of a report.

    Args:
        series: The buckets.

    Returns:
        Their sum.
    """
    buckets = list(series)
    return UsageCountsOut(
        reads=sum(bucket.reads for bucket in buckets),
        searches=sum(bucket.searches for bucket in buckets),
        answers=sum(bucket.answers for bucket in buckets),
    )


def listed_groups(
    groups: list[UsageGroupOut], others: UsageGroupOut | None, limit: int
) -> tuple[list[UsageGroupOut], int]:
    """Sort the groups, most reads first, keep ``limit`` of them, and put ``others`` last.

    Args:
        groups: The named groups.
        others: The group of everyone not named, if any.
        limit: How many named groups to keep.

    Returns:
        The groups listed, and how many there are in all.
    """
    ordered = sorted(
        groups,
        key=lambda group: (
            -group.reads,
            -group.searches,
            -group.answers,
            group.library or group.username or "",
            group.token_id or "",
        ),
    )
    listed = ordered[:limit] + ([] if others is None else [others])
    return listed, len(groups) + (others is not None)
