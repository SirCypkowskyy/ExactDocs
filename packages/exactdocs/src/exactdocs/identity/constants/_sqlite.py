"""Constants of the SQL identity store."""

from datetime import timedelta
from typing import Final

MAX_CONCURRENT_SIGN_IN_TURNS: Final[int] = 4
"""Sign-in throttle transactions one process runs at once, well below the database pool's size: the
rest wait in the process without a connection, so a sign-in flood cannot take the pool from the
instance's other readers.
"""
SIGN_IN_TURN_TIMEOUT: Final[timedelta] = timedelta(seconds=5)
"""Longest a sign-in attempt waits for its turn on its keys, in the process and then again in the
database (PostgreSQL's ``lock_timeout``). An attempt that runs out is refused with this as its
``Retry-After``, uncounted (it fails closed); a right password's reset is then skipped.
"""
FORGOTTEN_SIGN_INS_PER_TURN: Final[int] = 256
"""Remembered sign-ins ``forget_remembered`` deletes in one turn (one transaction). Each key is one
PostgreSQL advisory lock held to the end of the transaction, and the shared lock table only holds
``max_locks_per_transaction`` (default 64) times ``max_connections`` of them: one turn for every key
of a username with tens of thousands of remembered addresses ran out of it and failed every time.
"""
_LOCK_NOT_AVAILABLE: Final[str] = "55P03"
"""PostgreSQL's SQLSTATE for a lock wait that hit ``lock_timeout``."""
_SIGN_IN_LOCKS: Final[int] = 0x45584449
"""First key ("EXDI") of the two-key PostgreSQL advisory locks that make the sign-in throttle's
read-then-write atomic across processes; the second is ``hashtext`` of the throttle key."""

ACCOUNTS_PER_QUERY: Final[int] = 500
"""How many account IDs one ``IN (...)`` list holds when the leaderboard asks who opted in
(#510); longer lists are asked in turns, within every database's limit on bound parameters."""
