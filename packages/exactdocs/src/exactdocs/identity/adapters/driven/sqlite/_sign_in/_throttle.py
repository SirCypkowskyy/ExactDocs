"""The sign-in throttle's counts and remembered sign-ins, shared by every process."""

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.identity.adapters.driven.sqlite._sign_in._prune import prune
from exactdocs.identity.adapters.driven.sqlite._sign_in._turn_timeout import TurnTimeoutError
from exactdocs.identity.adapters.driven.sqlite._sign_in._turns import SignInTurns
from exactdocs.identity.adapters.driven.sqlite._stamps import from_optional_stamp, to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import failed_sign_ins, known_sign_ins
from exactdocs.identity.constants import (
    FORGET_FAILURES_AFTER,
    FORGOTTEN_SIGN_INS_PER_TURN,
    REMEMBER_SIGN_INS_FOR,
)
from exactdocs.identity.models import FailedSignIns, known_sign_ins_prefix


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteFailedSignInLog(SignInTurns):
    """Implements ``ports.driven.FailedSignInLog`` in the database, for every process at once.

    Used on PostgreSQL, where several processes serve one instance and must share the counts
    (on SQLite one process serves, and ``InMemoryFailedSignInLog`` is enough). Each
    read-then-write is one transaction that first takes its turn on the keys it touches: on
    PostgreSQL a transaction-level advisory lock per key (``_SIGN_IN_LOCKS``, taken in key order
    so two attempts cannot deadlock), on SQLite ``BEGIN IMMEDIATE``. Attempts on other keys do
    not wait, nor do the instance's other writers (it does not take their write turn).

    Before taking a connection, an attempt first waits its turn in the process: one
    ``asyncio.Lock`` per key, then one of ``max_concurrent`` slots. So a flood of attempts on one
    username holds one connection per process, not the whole pool, and the instance's other
    readers are not held up. Each wait (in the process, then PostgreSQL's ``lock_timeout``) lasts
    at most ``turn_timeout``. When it runs out, ``charge`` fails closed: the attempt is refused
    with ``turn_timeout`` as its wait and nothing is counted. ``refund``, ``forget`` and
    ``remember_sign_in`` only make the throttle more lenient, so they are skipped (and logged).
    ``forget_remembered`` makes it stricter, but runs after a password reset that is already
    done: it stops there too, and returns ``False`` so the reset can say so. It takes its keys'
    turns ``forgotten_per_turn`` at a time, so a username with many remembered addresses does not
    fill PostgreSQL's lock table in one transaction.

    Old rows are pruned when one is written, without a background job: a charge deletes the
    counts with no failure for ``FORGET_FAILURES_AFTER`` (they no longer hold anyone back), a
    remembered sign-in those older than ``REMEMBER_SIGN_INS_FOR``. On PostgreSQL the prune skips
    rows another attempt has locked, so it never waits for, nor deadlocks with, that attempt.
    """

    forgotten_per_turn: int = FORGOTTEN_SIGN_INS_PER_TURN
    """Remembered sign-ins ``forget_remembered`` deletes in one turn."""

    async def charge(self, keys: Sequence[str], now: datetime) -> timedelta:
        """Count one attempt against every key unless one must wait; return the longest wait.

        Args:
            keys: The throttle keys the attempt counts against.
            now: When the attempt is made.

        Returns:
            The longest wait among the keys; when above zero nothing was counted.
        """
        if not keys:  # no address and no valid username: nothing to count against
            return timedelta(0)
        try:
            async with self._turn(keys) as connection:
                return await self._charge(connection, keys, now)
        except TurnTimeoutError:
            return self.turn_timeout  # fail closed: refused, and nothing counted

    async def refund(self, key: str, charged_at: datetime) -> None:
        """Take back the attempt charged under ``key`` at ``charged_at``.

        Args:
            key: The throttle key.
            charged_at: When the attempt to take back was charged.
        """
        try:
            async with self._turn([key]) as connection:
                await self._refund(connection, key, charged_at)
        except TurnTimeoutError:
            logger.warning("Sign-in throttle busy: an attempt was not refunded")

    async def get(self, key: str) -> FailedSignIns | None:
        """Return the record under ``key``, or ``None``.

        Args:
            key: The throttle key.

        Returns:
            The record, or ``None`` when there is none.
        """
        async with self.engine.connect() as connection:
            return (await self._records(connection, [key])).get(key)

    async def forget(self, key: str) -> bool:
        """Drop the record under ``key``.

        Args:
            key: The throttle key.

        Returns:
            ``True`` once no record is left (dropped, or there was none); ``False`` when the
            key's turn did not come within ``turn_timeout`` and the record was left as it was.
        """
        try:
            # In the key's turn: a charge reading the count meanwhile would write it back after.
            async with self._turn([key]) as connection:
                await connection.execute(
                    delete(failed_sign_ins).where(failed_sign_ins.c.key == key)
                )
        except TurnTimeoutError:
            logger.warning("Sign-in throttle busy: a username's count was not reset")
            return False
        return True

    async def forget_remembered(self, username: str) -> bool:
        """Forget every address remembered for ``username``, in the turn of each one.

        The keys are read first, then deleted in key order, ``forgotten_per_turn`` at a time: each
        batch takes its keys' turns at once (as ``charge`` takes its keys') and deletes exactly
        those rows, so a ``remember_sign_in`` holding one of them finishes first and is deleted
        after. A sign-in remembered for a new address after the read stays: normally one made with
        the new password, as the reset set it before; one that checked the old password just
        before the reset and is still in flight could stay too, as the session it is about to
        start would.

        Args:
            username: The (normalised) username.

        Returns:
            ``True`` once none is left (dropped, or there was none); ``False`` when a batch's turn
            did not come within ``turn_timeout``. The batches before it stay forgotten, that one
            and the rest are kept, and running it again carries on.
        """
        prefix = known_sign_ins_prefix(username)
        query = select(known_sign_ins.c.key).where(
            known_sign_ins.c.key.startswith(prefix, autoescape=True)
        )
        async with self.engine.connect() as connection:
            keys = sorted((await connection.execute(query)).scalars())
        for start in range(0, len(keys), self.forgotten_per_turn):
            batch = keys[start : start + self.forgotten_per_turn]
            try:
                async with self._turn([f"known:{key}" for key in batch]) as connection:
                    await connection.execute(
                        delete(known_sign_ins).where(known_sign_ins.c.key.in_(batch))
                    )
            except TurnTimeoutError:
                logger.warning("Sign-in throttle busy: a username's remembered sign-ins were kept")
                return False
        return True

    async def remember_sign_in(self, key: str, now: datetime) -> None:
        """Remember the sign-in at ``now``, pruning those too old to count.

        Args:
            key: The sign-in (a username at an address).
            now: When it succeeded.
        """
        try:
            async with self._turn([f"known:{key}"]) as connection:
                await connection.execute(delete(known_sign_ins).where(known_sign_ins.c.key == key))
                await connection.execute(
                    insert(known_sign_ins).values(key=key, signed_in_at=to_stamp(now))
                )
                await prune(connection, known_sign_ins.c.signed_in_at, now - REMEMBER_SIGN_INS_FOR)
        except TurnTimeoutError:
            logger.warning("Sign-in throttle busy: a sign-in was not remembered")

    async def signed_in_before(self, key: str, now: datetime) -> bool:
        """Whether ``key`` succeeded within ``REMEMBER_SIGN_INS_FOR`` of ``now``.

        Args:
            key: The sign-in (a username at an address).
            now: The moment to look back from.

        Returns:
            ``True`` when it did.
        """
        query = select(known_sign_ins.c.signed_in_at).where(known_sign_ins.c.key == key)
        async with self.engine.connect() as connection:
            last = (await connection.execute(query)).scalar()
        return last is not None and now - datetime.fromisoformat(last) < REMEMBER_SIGN_INS_FOR

    async def _charge(
        self, connection: AsyncConnection, keys: Sequence[str], now: datetime
    ) -> timedelta:
        """``charge``'s read-then-write, in the transaction holding the turn on ``keys``.

        Args:
            connection: The connection, in that transaction.
            keys: The throttle keys the attempt counts against.
            now: When the attempt is made.

        Returns:
            The longest wait among the keys; when above zero nothing was counted.
        """
        records = await self._records(connection, keys)
        wait = max((r.wait(now) for r in records.values()), default=timedelta(0))
        if wait > timedelta(0):
            return wait
        counted = {
            key: (
                records[key].plus_one(now)
                if key in records
                else FailedSignIns(count=1, last_at=now)
            )
            for key in dict.fromkeys(keys)
        }
        await self._replace(connection, counted)
        await prune(connection, failed_sign_ins.c.last_at, now - FORGET_FAILURES_AFTER)
        return timedelta(0)

    async def _refund(self, connection: AsyncConnection, key: str, charged_at: datetime) -> None:
        """``refund``'s read-then-write, in the transaction holding the turn on ``key``.

        Args:
            connection: The connection, in that transaction.
            key: The throttle key.
            charged_at: When the attempt to take back was charged.
        """
        record = (await self._records(connection, [key])).get(key)
        if record is None:
            return
        if (fewer := record.refunded(charged_at)) is None:
            await connection.execute(delete(failed_sign_ins).where(failed_sign_ins.c.key == key))
        else:
            await self._replace(connection, {key: fewer})

    @staticmethod
    async def _records(
        connection: AsyncConnection, keys: Iterable[str]
    ) -> dict[str, FailedSignIns]:
        """Read the records under ``keys``.

        Args:
            connection: The connection to read with.
            keys: The throttle keys.

        Returns:
            The records found, by key.
        """
        query = select(failed_sign_ins).where(failed_sign_ins.c.key.in_(list(keys)))
        return {
            row.key: FailedSignIns(
                count=row.failures,
                last_at=datetime.fromisoformat(row.last_at),
                previous_at=from_optional_stamp(row.previous_at),
            )
            for row in await connection.execute(query)
        }

    @staticmethod
    async def _replace(connection: AsyncConnection, records: dict[str, FailedSignIns]) -> None:
        """Store ``records`` in place of what their keys held.

        The caller holds the turn on those keys, so nobody else writes them meanwhile.

        Args:
            connection: The connection, in the transaction holding the turn.
            records: The records to store, by key.
        """
        await connection.execute(delete(failed_sign_ins).where(failed_sign_ins.c.key.in_(records)))
        await connection.execute(
            insert(failed_sign_ins),
            [
                {
                    "key": key,
                    "failures": record.count,
                    "last_at": to_stamp(record.last_at),
                    "previous_at": None
                    if record.previous_at is None
                    else to_stamp(record.previous_at),
                }
                for key, record in records.items()
            ],
        )


logger = logging.getLogger(__name__)
