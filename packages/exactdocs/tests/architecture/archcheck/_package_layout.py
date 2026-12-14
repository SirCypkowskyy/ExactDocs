"""Directory-level rules: how many modules sit side by side and how they are named."""

from collections import Counter, defaultdict
from pathlib import PurePosixPath

from archcheck.constants import (
    EXCLUDED_PARTS,
    FAMILY_EXEMPT,
    FILLER_WORDS,
    MAX_FAMILY,
    MAX_MODULES,
)
from archcheck.diagnostic import Violation
from archcheck.module import Module
from archcheck.rules import Rule


def package_layout(modules: list[Module]) -> list[Violation]:
    """Report crowded directories, sibling families and names that say nothing new.

    Args:
        modules: Every source module of the report.

    Returns:
        One ``package-width`` finding per directory over the limit, one ``module-family`` per
        shared prefix over the limit, and one ``module-name`` per badly named module.
    """
    folders: defaultdict[PurePosixPath, list[str]] = defaultdict(list)
    for module in modules:
        # The report reads migrations too (``read_sources(exclude=frozenset())``); skip them here.
        if module.path.name != "__init__.py" and EXCLUDED_PARTS.isdisjoint(module.path.parts):
            folders[module.path.parent].append(module.path.stem)
    findings = []
    for folder, stems in sorted(folders.items()):
        init = str(folder / "__init__.py")
        if len(stems) > MAX_MODULES:
            findings.append(
                Violation(
                    path=init, line=1, rule=Rule.PACKAGE_WIDTH, symbol="modules", value=len(stems)
                )
            )
        families = Counter(_prefix(stem) for stem in stems)
        findings.extend(
            Violation(path=init, line=1, rule=Rule.MODULE_FAMILY, symbol=f"{prefix}_*", value=count)
            for prefix, count in sorted(families.items())
            if count > MAX_FAMILY and prefix not in FAMILY_EXEMPT
        )
        package = folder.name.lstrip("_")
        findings.extend(
            Violation(path=str(folder / f"{stem}.py"), line=1, rule=Rule.MODULE_NAME, symbol=stem)
            for stem in sorted(stems)
            if _says_nothing(stem.lstrip("_"), package)
        )
    return findings


def _prefix(stem: str) -> str:
    """First word of a module name, ignoring the private underscore.

    Args:
        stem: Module name without ``.py``.

    Returns:
        The text before the first underscore.
    """
    return stem.lstrip("_").split("_", 1)[0]


def _says_nothing(name: str, package: str) -> bool:
    """Whether a name repeats its package, in singular or plural, or ends in a filler word.

    Args:
        name: Module name without ``.py`` or a leading underscore.
        package: Name of the directory holding it, without a leading underscore.

    Returns:
        True for ``cli/cli_library.py``, ``cli/run_cli.py``, ``providers/get_provider.py``,
        ``text_utils.py`` or ``utils.py``.
    """
    one, single = package.removesuffix("s"), name.removesuffix("s")
    repeats = single != one and (
        name.startswith((f"{one}_", f"{one}s_")) or single.endswith(f"_{one}")
    )
    return repeats or name.rsplit("_", 1)[-1] in FILLER_WORDS
