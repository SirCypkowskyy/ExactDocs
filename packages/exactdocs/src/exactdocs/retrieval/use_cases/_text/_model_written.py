"""Make text a model wrote safe to show."""

import unicodedata


def model_text(text: str, limit: int) -> str:
    """Make model-written text safe to show: no control characters, at most ``limit`` long.

    Args:
        text: What the model wrote (a justification, a read call's argument).
        limit: The most characters kept.

    Returns:
        The text with every control or format character (newlines too) replaced by a space,
        cut to ``limit`` characters (``...`` at the end when it was cut).
    """
    clean = "".join(" " if unicodedata.category(c).startswith("C") else c for c in text).strip()
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def model_markdown(text: str, limit: int) -> str:
    """Make a model-written Markdown answer safe to show: no control characters but line breaks.

    Args:
        text: What the model wrote.
        limit: The most characters kept.

    Returns:
        The text with every control or format character removed but line feeds and tabs
        (carriage returns too), cut to ``limit`` characters (``...`` at the end when it was cut).
    """
    kept = "".join(
        c for c in text if c in "\n\t" or not unicodedata.category(c).startswith("C")
    ).strip()
    return kept if len(kept) <= limit else kept[: limit - 3] + "..."
