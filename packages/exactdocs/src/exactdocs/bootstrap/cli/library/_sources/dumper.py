"""Quote ambiguous strings for YAML 1.2 readers."""

import yaml

from exactdocs.bootstrap.cli.constants import YAML_12_PLAIN_SCALAR


class ExportDumper(yaml.SafeDumper):
    """``SafeDumper`` that also quotes text a YAML 1.2 reader would take for a number or null."""

    @staticmethod
    def represent_text(dumper: yaml.SafeDumper, text: str) -> yaml.ScalarNode:
        """Represent a string; quoted when YAML 1.2 would read it plain as something else.

        PyYAML follows YAML 1.1, so it writes ``1e3`` or ``0o17`` plain; an editor that checks the
        file with the JSON Schema reads them as numbers. ``read_sources`` reads them as text
        either way.

        Args:
            dumper: The dumper.
            text: The string.

        Returns:
            The node.
        """
        if YAML_12_PLAIN_SCALAR.fullmatch(text):
            return dumper.represent_scalar("tag:yaml.org,2002:str", text, style="'")
        return dumper.represent_str(text)


ExportDumper.add_representer(str, ExportDumper.represent_text)
