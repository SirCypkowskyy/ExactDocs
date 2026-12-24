"""``UntrustedText``: repository text kept out of a Prefab app's templates."""

from prefab_ui.rx import Rx


class UntrustedText:
    """Untrusted text kept in a Prefab app's state, out of its component tree.

    Prefab evaluates ``{{ expression }}`` in component text. A field that is exactly one
    ``{{ key }}`` gets the state's value as it is, never evaluated again, so repository text goes
    in the state and the components name it by key.
    """

    def __init__(self) -> None:
        """Start with no text."""
        self.state: dict[str, str] = {}

    def ref(self, text: str) -> str:
        """Keep ``text`` in the state under a new key.

        Args:
            text: Untrusted text.

        Returns:
            The template that shows it: ``{{ key }}``.
        """
        key = f"text_{len(self.state)}"
        self.state[key] = text
        return str(Rx(key))
