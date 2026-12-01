"""The write-turn benchmark: ``just write-turn-bench`` (docs/benchmark/ingestion/write-turns.md).

As in ``run_golden.py``, the test-support directory (the importer wiring and the fixture
repository) is put on the path before the module is imported.
"""

import sys
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "fixtures"))

if __name__ == "__main__":
    sys.exit(import_module("retrieval_eval.write_turn_bench").main())
