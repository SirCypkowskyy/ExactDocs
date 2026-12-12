"""Write the non-blocking Python inventory for review."""

import json
from pathlib import Path

from archcheck import read_sources
from archcheck.constants import GENERATED_PARTS
from archcheck.report import analyze


def main() -> None:
    """Write all authored Python paths, including Alembic revisions."""
    output = Path("reports/architecture-python.json")
    output.parent.mkdir(exist_ok=True)
    modules = read_sources(exclude=GENERATED_PARTS)
    assert {"exactdocs", "exactdocs-kernel"} <= {m.path.parts[1] for m in modules}
    result = analyze(modules)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
