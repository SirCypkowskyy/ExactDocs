"""The search load benchmark: ``just load-bench`` (docs/evals/load.md).

As in ``run_ingestion_bench.py``, the test-support directory (the importer wiring) is put on the
path before the CLI is imported.
"""

import sys
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "fixtures"))

if __name__ == "__main__":
    sys.exit(import_module("load_bench.cli").main())
