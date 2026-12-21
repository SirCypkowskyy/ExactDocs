"""US dollars from the millionths the spend ledger counts in."""

from exactdocs.retrieval.constants._spending import MICROS_PER_USD


def dollars(micros: int | None) -> float | None:
    """Turn millionths of a US dollar into dollars.

    Args:
        micros: Millionths, or ``None``.

    Returns:
        US dollars, or ``None``.
    """
    return None if micros is None else micros / MICROS_PER_USD
