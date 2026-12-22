"""Ask a question on the terminal without touching stdout, which may be a file or ``--json``."""

import sys


def ask(question: str) -> str:
    """Write a question to stderr and read the answer from one line of stdin.

    ``input`` would write the question to stdout, and so into a redirected file.

    Args:
        question: What to ask, with its trailing space.

    Returns:
        The answer, without its line ending.

    Raises:
        EOFError: Stdin is empty.
    """
    sys.stderr.write(question)
    sys.stderr.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    return line.rstrip("\r\n")
