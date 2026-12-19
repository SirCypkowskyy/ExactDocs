"""The access log: who changed whose access to a library, and when."""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, false, func, insert, or_, select, tuple_
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import access_events
from exactdocs.identity.models import (
    AccessChange,
    AccessEvent,
    AccessLogFilter,
    AccountId,
    LibraryRole,
    RoleRule,
    RuleGrant,
    RuleSource,
    SubjectKind,
)
from exactdocs_kernel import Sort, SortValue


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteAccessLog:
    """Implements ``ports.driven.AccessLog`` (SQLite and PostgreSQL)."""

    engine: AsyncEngine
    """The database engine."""

    async def record(self, event: AccessEvent) -> None:
        """Append an event.

        Args:
            event: What changed, by whom and when.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                insert(access_events).values(
                    id=event.id,
                    library=event.library,
                    at=to_stamp(event.at),
                    actor=event.actor,
                    change=event.change.value,
                    kind=None if event.kind is None else event.kind.value,
                    subject=event.subject,
                    role=None if event.role is None else event.role.value,
                    previous_role=None
                    if event.previous_role is None
                    else event.previous_role.value,
                    rule=None if event.rule is None else _rule_json(event.rule),
                )
            )

    async def search(
        self,
        where: AccessLogFilter,
        *,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> list[AccessEvent]:
        """Return the events that match, in ``sort`` order, after the ``after`` key.

        A keyset query: ``(sort value, id)`` compares as a row, in the sort's direction. The
        text columns compare by code point on both databases (PostgreSQL's are collated ``C``
        by the migration), as Python compares str, and ``at`` is fixed-width UTC text
        (``to_stamp``), so it sorts in time order. ``(at, id)``, ``(library, at, id)``,
        ``(actor, at, id)`` and ``(subject, at, id)`` are indexed for the default order. An
        offset is the database's ``OFFSET`` over the same order.

        Args:
            where: Which events.
            sort: The order.
            after: The sort value and ID of the last event of the previous page.
            limit: Most events returned.
            offset: How many of the matching events in order (after ``after``) to skip first.

        Returns:
            Up to ``limit`` events, in order.
        """
        column = access_events.c[sort.field]
        key = access_events.c.id
        query = select(access_events).where(*_access_conditions(where))
        if after is not None:
            row, bound = tuple_(column, key), tuple_(*after)
            query = query.where(row < bound if sort.descending else row > bound)
        order = (column.desc(), key.desc()) if sort.descending else (column, key)
        query = query.order_by(*order).limit(limit)
        if offset:
            query = query.offset(offset)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [_access_event(row) for row in rows]

    async def count(self, where: AccessLogFilter) -> int:
        """Count the events that match.

        Args:
            where: Which events.

        Returns:
            How many there are.
        """
        query = select(func.count()).select_from(access_events).where(*_access_conditions(where))
        async with self.engine.connect() as connection:
            return (await connection.execute(query)).scalar_one()


def _access_conditions(where: AccessLogFilter) -> list[Any]:
    """Return the ``WHERE`` conditions of an access log filter.

    Args:
        where: Which events.

    Returns:
        The conditions, all of which must hold.
    """
    conditions: list[Any] = []
    if where.library is not None:
        conditions.append(access_events.c.library == where.library)
    if where.changes is not None:
        conditions.append(access_events.c.change.in_(sorted(c.value for c in where.changes)))
    if where.newer_than is not None:
        conditions.append(access_events.c.id > where.newer_than)
    if where.actor is not None:
        conditions.append(access_events.c.actor == where.actor)
    if where.subjects is not None:
        conditions.append(
            or_(
                false(),
                *(
                    and_(access_events.c.kind == kind.value, access_events.c.subject == subject)
                    for kind, subject in sorted(where.subjects)
                ),
            )
        )
    if where.at_after is not None:
        conditions.append(access_events.c.at >= to_stamp(where.at_after))
    if where.at_before is not None:
        conditions.append(access_events.c.at < to_stamp(where.at_before))
    return conditions


def _access_event(row: Row[Any]) -> AccessEvent:
    """Map an ``access_events`` row to its entity.

    Args:
        row: The row.

    Returns:
        The event.
    """
    return AccessEvent(
        id=row.id,
        library=row.library,
        at=datetime.fromisoformat(row.at),
        actor=None if row.actor is None else AccountId(row.actor),
        change=AccessChange(row.change),
        kind=None if row.kind is None else SubjectKind(row.kind),
        subject=row.subject,
        role=None if row.role is None else LibraryRole(row.role),
        previous_role=None if row.previous_role is None else LibraryRole(row.previous_role),
        rule=None if row.rule is None else _rule_from_json(row.rule),
    )


def _rule_json(rule: RoleRule) -> str:
    """Write a rule as an access event keeps it: as it was, even once it is removed.

    Args:
        rule: The rule.

    Returns:
        Its JSON.
    """
    return json.dumps(
        {
            "id": rule.id,
            "provider": rule.provider,
            "source": rule.source.value,
            "value": rule.value,
            "grant": rule.grant.value,
            "libraries": None if rule.libraries is None else sorted(rule.libraries),
            "created_by": rule.created_by,
            "created_at": None if rule.created_at is None else to_stamp(rule.created_at),
        }
    )


def _rule_from_json(text: str) -> RoleRule:
    """Read a rule an access event keeps.

    Args:
        text: Its JSON.

    Returns:
        The rule.
    """
    data = json.loads(text)
    return RoleRule(
        id=data["id"],
        provider=data["provider"],
        source=RuleSource(data["source"]),
        value=data["value"],
        grant=RuleGrant(data["grant"]),
        libraries=None if data["libraries"] is None else frozenset(data["libraries"]),
        created_by=None if data["created_by"] is None else AccountId(data["created_by"]),
        created_at=None
        if data["created_at"] is None
        else datetime.fromisoformat(data["created_at"]),
    )
