"""Identify disallowed YAML anchors and aliases with their source location."""

import yaml


class AnchorRefusedError(yaml.YAMLError):
    """The sources file uses a YAML anchor or alias."""

    def __init__(self, mark: yaml.Mark | None) -> None:
        """Keep where the anchor or alias is.

        Args:
            mark: Its position in the file, if known.
        """
        super().__init__("anchor or alias")
        self.problem_mark = mark
