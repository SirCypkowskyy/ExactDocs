"""Functions the DTO validators share: cleaning a text a person typed."""

import unicodedata


def clean(text: str) -> str:
    r"""Drop control and format characters (zero-width, bidi, tags, escapes); keep \n and \t.

    Args:
        text: Text a user typed.

    Returns:
        The text without those characters.
    """
    return "".join(
        c for c in text if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Co", "Cs"}
    )
