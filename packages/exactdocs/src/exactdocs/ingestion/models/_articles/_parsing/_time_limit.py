"""The time one file may take: checked by the code that reads it, so the work itself stops."""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from time import thread_time

from exactdocs.ingestion.constants._models import MAX_FILE_SECONDS
from exactdocs.ingestion.errors import FileTooSlowError

_deadline: ContextVar[float | None] = ContextVar("exactdocs_file_deadline", default=None)
"""The thread's processor time at which the file being read has had its share; None: no limit."""


@contextmanager
def time_limit() -> Generator[None]:
    """Give the work inside ``MAX_FILE_SECONDS`` of this thread's processor time.

    Processor time, so that a busy server or a computer that slept takes nothing from the file.
    Enter it in the thread that does the work, not around an ``await``.

    Yields:
        Nothing.
    """
    token = _deadline.set(thread_time() + MAX_FILE_SECONDS)
    try:
        yield
        check_time()  # also when the work caught the error, as the converters do
    finally:
        _deadline.reset(token)


def check_time() -> None:
    """Stop when the file being read is out of time; nothing outside ``time_limit``.

    Raises:
        FileTooSlowError: The file took longer than ``MAX_FILE_SECONDS``.
    """
    deadline = _deadline.get()
    if deadline is not None and thread_time() > deadline:
        raise FileTooSlowError
