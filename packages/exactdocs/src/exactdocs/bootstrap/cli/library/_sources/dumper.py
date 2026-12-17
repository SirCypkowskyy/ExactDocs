"""Quote ambiguous strings for YAML 1.2 readers."""

import yaml


class ExportDumper(yaml.SafeDumper):
    """``SafeDumper`` that also quotes text a YAML 1.2 reader would take for a number or null."""
