"""Fit a library's rules into the room ``query-docs`` gives them."""

from collections.abc import Sequence

from exactdocs.retrieval.constants._queries import RULE_FRAMING_CHARS, RULES_FRAMING_CHARS


def fit_rules(rules: Sequence[str], room: int) -> list[str]:
    """Take the library's rules in order until one does not fit ``room``; they precede any chunk.

    The agent sees a prefix of what the authors wrote, never a later rule without an earlier one.

    Args:
        rules: The library's rules, in order.
        room: The characters the rules may take.

    Returns:
        The leading rules that fit.
    """
    used, kept = RULES_FRAMING_CHARS, []
    for rule in rules:
        if used + RULE_FRAMING_CHARS + len(rule) > room:
            break
        kept.append(rule)
        used += RULE_FRAMING_CHARS + len(rule)
    return kept
