"""The images of README HTML."""

from html.parser import HTMLParser


class HtmlImages(HTMLParser):
    """Collect every ``<img>`` of a piece of README HTML as ``(alt, src)``, in order."""

    def __init__(self) -> None:
        """Start with no images; character references are decoded."""
        super().__init__(convert_charrefs=True)
        self.images: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Note an image's ``alt`` and ``src``.

        Args:
            tag: The tag's name, lowercased.
            attrs: Its attributes.
        """
        if tag == "img":
            values = {name: value or "" for name, value in attrs}
            self.images.append((values.get("alt", ""), values.get("src", "")))
