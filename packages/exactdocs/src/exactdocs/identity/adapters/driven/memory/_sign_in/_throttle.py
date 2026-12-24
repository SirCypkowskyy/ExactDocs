"""Failed sign-ins and remembered ones, counted in this process."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from exactdocs.identity.constants import (
    FREE_FAILURES,
    MAX_FAILED_SIGN_IN_KEYS,
    REMEMBER_SIGN_INS_FOR,
)
from exactdocs.identity.models import FailedSignIns, known_sign_ins_prefix


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryFailedSignInLog:
    """Implements ``ports.driven.FailedSignInLog`` in the process's memory. Used on SQLite.

    A restart forgets everything, and each process counts its own: on PostgreSQL, where several
    processes serve, ``SqliteFailedSignInLog`` shares the counts instead.
    ``charge`` never awaits, so on one event loop the check and the count cannot interleave
    with another attempt's. At most ``max_keys`` counts and ``max_keys`` remembered sign-ins are
    kept. Dict order is "least recently changed first", which is also oldest ``last_at`` first.
    When full, the oldest count that does not hold anyone back (under ``FREE_FAILURES``, or
    forgotten) is dropped, and only when every count does, the oldest of all: a flood of
    made-up usernames then pushes out its own records, not a live throttle on a real one.
    """

    max_keys: int = MAX_FAILED_SIGN_IN_KEYS
    """Most counts, and most remembered sign-ins, kept."""
    records: dict[str, FailedSignIns] = field(default_factory=dict)
    """The failure counts by throttle key, least recently changed first."""
    sign_ins: dict[str, datetime] = field(default_factory=dict)
    """When each sign-in key last succeeded, least recent first."""

    async def charge(self, keys: Sequence[str], now: datetime) -> timedelta:
        """Count one attempt against every key unless one must wait; return the longest wait.

        Args:
            keys: The throttle keys of the attempt (its address and its username).
            now: When the attempt is made.

        Returns:
            The longest wait among the keys; zero when the attempt was counted and may go ahead.
        """
        records = {key: self.records.get(key) for key in keys}
        wait = max((r.wait(now) for r in records.values() if r), default=timedelta(0))
        if wait > timedelta(0):
            return wait
        for key, record in records.items():
            self._put(key, record.plus_one(now) if record else FailedSignIns(count=1, last_at=now))
        return timedelta(0)

    async def refund(self, key: str, charged_at: datetime) -> None:
        """Take back the attempt charged under ``key`` at ``charged_at``; its place stays.

        Args:
            key: The throttle key.
            charged_at: The ``now`` the attempt was charged with.
        """
        record = self.records.get(key)
        if record is None:
            return
        if (fewer := record.refunded(charged_at)) is None:
            del self.records[key]
        else:
            self.records[key] = fewer

    async def get(self, key: str) -> FailedSignIns | None:
        """Return the record under ``key``, or ``None``.

        Args:
            key: The throttle key.

        Returns:
            The record, or ``None``.
        """
        return self.records.get(key)

    async def forget(self, key: str) -> bool:
        """Drop the record under ``key``.

        Args:
            key: The throttle key.

        Returns:
            Always ``True``: the process's memory is never busy.
        """
        self.records.pop(key, None)
        return True

    async def forget_remembered(self, username: str) -> bool:
        """Forget every address remembered for ``username``.

        Args:
            username: The username.

        Returns:
            Always ``True``: the process's memory is never busy.
        """
        prefix = known_sign_ins_prefix(username)
        for key in [k for k in self.sign_ins if k.startswith(prefix)]:
            del self.sign_ins[key]
        return True

    async def remember_sign_in(self, key: str, now: datetime) -> None:
        """Remember the sign-in as the most recent one, dropping the oldest when full.

        Args:
            key: The sign-in key.
            now: When the sign-in succeeded.
        """
        self.sign_ins.pop(key, None)
        while len(self.sign_ins) >= self.max_keys:
            del self.sign_ins[next(iter(self.sign_ins))]
        self.sign_ins[key] = now

    async def signed_in_before(self, key: str, now: datetime) -> bool:
        """Whether ``key`` succeeded within ``REMEMBER_SIGN_INS_FOR``.

        Args:
            key: The sign-in key.
            now: The current time.

        Returns:
            ``True`` when it did.
        """
        last = self.sign_ins.get(key)
        return last is not None and now - last < REMEMBER_SIGN_INS_FOR

    def _put(self, key: str, failures: FailedSignIns) -> None:
        """Store ``failures`` under ``key`` as the most recent record, making room when full.

        Args:
            key: The throttle key.
            failures: The new record.
        """
        self.records.pop(key, None)  # re-inserted below as the most recent
        if len(self.records) >= self.max_keys:
            del self.records[self._least_needed(failures.last_at)]
        self.records[key] = failures

    def _least_needed(self, now: datetime) -> str:
        """Pick the record to drop when the log is full.

        Args:
            now: The time of the attempt being stored.

        Returns:
            The key of the oldest record that holds no one back, else of the oldest record.
        """
        for key, record in self.records.items():
            if record.count < FREE_FAILURES or record.is_forgotten(now):
                return key
        return next(iter(self.records))
