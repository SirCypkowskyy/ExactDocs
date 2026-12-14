"""Functions the DTO validators share: cleaning a text and a ref of the sources file."""

import unicodedata

from exactdocs.ingestion.constants import (
    FULL_SHA,
    SHORT_SHA,
)


def source_ref(ref: str) -> str:
    """Check one declared ref; a full commit SHA is spelled lower-case, as versions are.

    Args:
        ref: The ref as declared.

    Returns:
        The ref to compare with versions.

    Raises:
        ValueError: It is blank, has spaces or control characters, or is a short commit SHA.
    """
    if not ref.strip() or any(c.isspace() or not c.isprintable() for c in ref):
        message = "a ref has no spaces or control characters"
        raise ValueError(message)
    if FULL_SHA.fullmatch(ref):
        return ref.lower()
    if SHORT_SHA.fullmatch(ref):
        message = (
            f"{ref!r} looks like a short commit SHA: "
            "declare the full SHA (40 hex characters, 64 for SHA-256)"
        )
        raise ValueError(message)
    return ref


def clean_text(text: str) -> str:
    r"""Drop control and format characters (zero-width, bidi, tags, escapes); keep \n and \t.

    Args:
        text: Text a user typed.

    Returns:
        The text without those characters.
    """
    return "".join(
        c for c in text if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Co", "Cs"}
    )
