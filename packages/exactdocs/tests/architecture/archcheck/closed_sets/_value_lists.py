"""Read a description for the values it offers as the alternatives of a closed set.

A list counts when two or more code-quoted values are joined by "or", a slash or a bar. A
comma list counts after "one of", "either" or "allowed values". A value may carry a note in
parentheses, and "or None" after the list does not open it.

Prose that merely mentions values does not count: examples after "e.g.", "for example" or
"such as"; an open set, where the list goes on with prose ("`admin` or `user`, or the group's
name"); and formats and placeholders, which are values with ``<``, ``{``, ``=``, ``#``, ``@``,
``?`` or ``://``, or longer ones that end in ``/``.

Known limits. A list joined by "and", one written without code quotes or in double quotes, a
comma list without one of the leads above (also inside parentheses or after a colon), and
values described one by one ("`any`: at least one; `all`: every one") are not read.
"""

from archcheck.constants import (
    ALTERNATIVE,
    CLOSED_LEAD,
    EXAMPLE_LEAD,
    FORMAT_VALUE,
    OPEN_TAIL,
    QUOTED_VALUE,
    VALUE_LIST,
)


def listed_values(text: str) -> list[str]:
    """Values a description offers as the alternatives of a closed set.

    Args:
        text: Docstring, description or ``Args:`` entry of one field.

    Returns:
        The values of the first list that counts, or nothing when the text only mentions values.
    """
    text = " ".join(text.split())
    for run in VALUE_LIST.finditer(text):
        before, after = text[: run.start()].rstrip(), text[run.end() :]
        values = [value[1] for value in QUOTED_VALUE.finditer(run[0])]
        closed = ALTERNATIVE.search(QUOTED_VALUE.sub("", run[0])) or CLOSED_LEAD.search(before)
        if not closed or EXAMPLE_LEAD.search(before) or OPEN_TAIL.match(after):
            continue
        if any(FORMAT_VALUE.search(value) for value in values):
            continue
        return values
    return []
