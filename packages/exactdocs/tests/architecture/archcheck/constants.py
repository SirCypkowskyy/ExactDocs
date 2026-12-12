"""Names and patterns recognized by the convention checks."""

import re

CONSTANT_NAME = re.compile(r"^_*[A-Z][A-Z0-9_]*$")
# `# conventions: allow-dict, allow-positional -- reason`; a later `# ...` comment ends the reason.
MARKER = re.compile(
    r"#\s*conventions:\s*(?P<names>[\w\s,-]+?)\s*(?:--\s*(?P<reason>[^#]*))?(?:#.*)?$"
)
# What each missing dataclass flag needs as an exception marker.
FLAG_MARKERS = {
    "frozen": "allow-mutable-dataclass",
    "slots": "allow-dict",
    "kw_only": "allow-positional",
}
DATACLASS_MODULES = {"dataclasses", "pydantic.dataclasses"}
MODEL_BASES = {"BaseModel", "BaseSettings", "RootModel"}
PROPERTY_DECORATORS = {"property", "cached_property", "computed_field"}
NO_VALUE = {"None", "NoReturn", "Never"}
SECTION = re.compile(r"^(?P<indent>\s*)(?P<name>[A-Z][A-Za-z ]*):\s*$")
ARGS_SECTIONS = {"Args", "Arguments"}
RETURNS_SECTIONS = {"Returns", "Return"}
YIELDS_SECTIONS = {"Yields", "Yield"}
