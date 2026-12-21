"""The events of README HTML that decide its title."""

from html.parser import HTMLParser

from exactdocs.ingestion.adapters.driven.readme._text import logo_name

type HeadEvent = tuple[str, str, str]
"""``("h1", title, "")``, ``("img", alt, src)`` or ``("text", "", "")``, in document order."""


class HtmlHead(HTMLParser):
    """Turn README HTML into ``HeadEvent``s: each ``<h1>``, image and piece of visible text."""

    def __init__(self) -> None:
        """Start with no events, outside any ``<h1>``; character references are decoded."""
        super().__init__(convert_charrefs=True)
        self.events: list[HeadEvent] = []
        self._h1: list[str] | None = None  # the text of the open <h1>
        self._h1_alt = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Open an ``<h1>``, or note an image: inside an ``<h1>`` its ``alt`` names the heading.

        Args:
            tag: The tag's name, lowercased.
            attrs: Its attributes.
        """
        values = {name: value or "" for name, value in attrs}
        if tag == "h1":
            self._h1, self._h1_alt = [], ""
        elif tag == "img" and self._h1 is not None:
            self._h1_alt = self._h1_alt or values.get("alt", "")
        elif tag == "img":
            self.events.append(("img", values.get("alt", ""), values.get("src", "")))

    def handle_endtag(self, tag: str) -> None:
        """Close an ``<h1>``: its text, else its image's ``alt``; empty, it is plain text.

        Args:
            tag: The tag's name, lowercased.
        """
        if tag == "h1" and self._h1 is not None:
            text = " ".join("".join(self._h1).split()) or logo_name(self._h1_alt)
            self.events.append(("h1", text, "") if text else ("text", "", ""))
            self._h1 = None

    def handle_data(self, data: str) -> None:
        """Collect the text of the open ``<h1>``, or note visible text.

        Args:
            data: Text between tags.
        """
        if self._h1 is not None:
            self._h1.append(data)
        elif data.strip():
            self.events.append(("text", "", ""))
