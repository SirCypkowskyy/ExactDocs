"""Filter control characters from server text before terminal output."""


def printable(text: str) -> str:
    """Drop control characters (a hostile server could send terminal escape sequences).

    Args:
        text: Text from the server.

    Returns:
        The text with only printable characters.
    """
    return "".join(c for c in text if c.isprintable())


def printable_text(text: str) -> str:
    """Like ``printable`` for a multi-line text: newlines and tabs stay (docs are read as text).

    Args:
        text: Text from the server.

    Returns:
        The text with only printable characters, newlines and tabs.
    """
    return "".join(c for c in text if c in "\n\t" or c.isprintable())
