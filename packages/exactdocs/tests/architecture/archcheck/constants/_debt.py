"""Where the debt ledger lives, who owns which shard, and the rules adopted after the ratchet."""

from pathlib import Path
from typing import Final

DEBT: Final[Path] = Path("packages/exactdocs/tests/architecture/debt.tsv")
"""Flat ledger of every finding. Read only from a base that predates the shards."""
DEBT_SHARDS: Final[Path] = DEBT.with_suffix("")
"""Directory of committed findings, one sorted file per owner and one row per offending symbol."""
DEBT_OWNERS: Final[dict[str, str]] = {
    "bootstrap": "packages/exactdocs/src/exactdocs/bootstrap/",
    "catalog": "packages/exactdocs/src/exactdocs/catalog/",
    "identity": "packages/exactdocs/src/exactdocs/identity/",
    "ingestion": "packages/exactdocs/src/exactdocs/ingestion/",
    "retrieval": "packages/exactdocs/src/exactdocs/retrieval/",
    "usage": "packages/exactdocs/src/exactdocs/usage/",
    "kernel": "packages/exactdocs-kernel/",
    "web": "web/",
}
"""Source prefix behind each shard. A path outside all of them cannot carry debt."""
