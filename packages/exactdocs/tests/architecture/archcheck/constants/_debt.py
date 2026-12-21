"""The debt ledger: its files, shard owners, reviewed limits and the rules adopted later."""

from pathlib import Path
from typing import Final

from archcheck.constants._layout import MAX_FAMILY, MAX_MODULES
from archcheck.constants._limits import MAX_LINES, MAX_OUT
from archcheck.rules import Rule

DEBT: Final[Path] = Path("packages/exactdocs/tests/architecture/debt.tsv")
"""Former flat ledger, replaced by the shards. Refused at head and at the base."""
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
DEBT_LIMITS: Final[dict[str, int]] = {
    Rule.MODULE_SIZE: MAX_LINES,
    Rule.PACKAGE_WIDTH: MAX_MODULES,
    Rule.MODULE_FAMILY: MAX_FAMILY,
    Rule.BUILDER_INPUTS: MAX_OUT,
    Rule.BUILDER_ORIGINS: MAX_OUT,
}
"""Numeric thresholds. Other violations count once per occurrence."""
PINNED_DEBT_LIMITS: Final[dict[str, int]] = {
    Rule.MODULE_SIZE: 300,
    Rule.PACKAGE_WIDTH: 9,
    Rule.MODULE_FAMILY: 2,
    Rule.BUILDER_INPUTS: 15,
    Rule.BUILDER_ORIGINS: 15,
}
"""Reviewed limits, independent of the thresholds loaded from web/scripts/constants.json."""
CANDIDATE: Final[Path] = Path("reports/debt")
"""Proposed shards for reviewing reductions after running the check."""
CHECKER: Final[Path] = DEBT.with_name("check_debt.py")
"""Presence in the base tree distinguishes an enforced comparison from initial adoption."""
ADOPTED: Final[Path] = DEBT.with_name("adopted")
"""One file per rule added after the ratchet, named after the rule, with the rows it found first."""
ADOPTABLE_RULES: Final[frozenset[str]] = frozenset(
    {
        Rule.BUILDER_TUPLE,
        Rule.BUILDER_ORIGINS,
        Rule.PACKAGE_WIDTH,
        Rule.MODULE_FAMILY,
        Rule.MODULE_NAME,
        Rule.SINGLE_IMPORTER,
        Rule.DUPLICATE_EXPORT,
        Rule.DOCUMENTED_ENUM,
    }
)
"""Rules added after the ratchet. Only these may have a list in ``adopted/``."""
WEB_ADOPTED: Final[Path] = ADOPTED / "web"
"""One file per rule the web analyzer took on after Python enforced it, with its first web rows."""
WEB_ADOPTABLE_RULES: Final[frozenset[str]] = frozenset({Rule.PACKAGE_WIDTH})
"""Rules the web analyzer added later. Only these may have a list in ``adopted/web/``."""
CHECKED_BRANCH: Final[str] = "origin/develop"
"""Every first-parent commit of this branch passed the debt check as a pull request."""
RELEASE_BRANCH: Final[str] = "origin/main"
"""The branch a release compares the checked branch with. It can still need a fifth field."""
DIRECTORY_RULES: Final[frozenset[str]] = frozenset({Rule.PACKAGE_WIDTH, Rule.MODULE_FAMILY})
"""Rules whose row sits on ``<dir>/__init__.py`` and counts the directory's other files. Such a
row stays with its directory: moving the ``__init__.py`` moves no allowance."""
ADOPTED_TUPLES: Final[Path] = ADOPTED / "builder-tuple.tsv"
"""Rows reviewed when the rule in the file name was added (#869). A base without it predates it."""
