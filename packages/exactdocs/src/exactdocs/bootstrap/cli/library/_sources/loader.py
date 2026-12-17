"""Reject aliases before PyYAML can expand them."""

import yaml

from exactdocs.bootstrap.cli.library._sources.anchor import AnchorRefusedError


class NoAliasLoader(yaml.SafeLoader):
    """``SafeLoader`` that refuses anchors and aliases while composing.

    Aliases are expanded on load, so a few hundred bytes of nested ``&a``/``*a`` can grow
    into gigabytes; the size cap does not bound that. A sources file has no use for them.
    """

    def compose_node(self, parent: yaml.Node | None, index: object) -> yaml.Node | None:
        """Compose the next node, unless it is an alias or carries an anchor.

        Args:
            parent: The node it belongs to.
            index: Its key or position in ``parent``.

        Returns:
            The node, as ``SafeLoader`` composes it.

        Raises:
            AnchorRefusedError: The node is an alias or carries an anchor.
        """
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None) is not None:
            raise AnchorRefusedError(event.start_mark)
        return super().compose_node(parent, index)
