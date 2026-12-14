"""Constants of the in-memory sign-in failure log."""

from typing import Final

MAX_FAILED_SIGN_IN_KEYS: Final[int] = 10_000
"""Enough for every address and username a busy instance sees in an hour, and small in memory (~200
bytes a record): a flood of made-up usernames cannot grow the log without bound.
"""
