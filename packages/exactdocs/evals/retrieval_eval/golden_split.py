"""The golden set's tuning and held-out parts (#732).

A variant whose settings were chosen on the questions it is scored on cannot be told from one
that fits them. So the golden set is split once, by a recorded seed, into a **tuning** part
(settings are chosen on it) and a **held-out** part (results are published from it), half of
every project's questions of every kind in each. ``golden/split.yaml`` records the seed, the
set the split was drawn from and the held-out cases by name; every other case is a tuning case,
so a case added later is one until the file lists it. Cases written after the draw for the
held-out part alone (#746) are listed apart, in ``added``. See docs/evals/golden-set.md.
"""

import random
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Final, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict
from pydantic_evals import Dataset

from retrieval_eval.dataset import Answer, CaseInfo, Question, RetrievalDataset
from retrieval_eval.golden import GOLDEN_DIR, GoldenCase

SPLIT_FILE: Final[Path] = GOLDEN_DIR / "split.yaml"
"""The recorded split."""
SPLIT_SEED: Final[int] = 732
"""The seed the recorded split was drawn with."""

type Part = Literal["tuning", "held-out"]
"""A part of the golden set: settings are chosen on ``tuning``, results published from
``held-out``."""
PARTS: Final[tuple[str, ...]] = get_args(Part.__value__)
"""Every part."""


class Split(BaseModel):
    """The recorded split: which cases are held out."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)

    seed: int
    """The seed ``draw_split`` was given."""
    drawn_from: str
    """The golden set's fingerprint when the split was drawn."""
    held_out: list[str]
    """The names of the drawn held-out cases."""
    added: list[str] = []
    """Cases written after the draw and held out whole (#746): nobody tuned on them or read
    their failures. The half-and-half rule holds for the drawn cases only."""

    @property
    def held(self) -> set[str]:
        """Every held-out case, drawn or added; every other case is a tuning case."""
        return {*self.held_out, *self.added}


def load_split(path: Path = SPLIT_FILE) -> Split:
    """Read the recorded split.

    Args:
        path: The YAML file.

    Returns:
        The split.
    """
    return Split.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _strata(cases: Sequence[GoldenCase]) -> dict[tuple[str, str], list[str]]:
    """Group case names by project and kind.

    Args:
        cases: The cases.

    Returns:
        The names of each ``(project, kind)``, in name order.
    """
    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    for case in cases:
        kind = case.metadata.kind if case.metadata else ""
        strata[case.inputs.project or "", kind].append(case.name or "")
    return {key: sorted(names) for key, names in sorted(strata.items())}


def draw_split(cases: Sequence[GoldenCase], seed: int = SPLIT_SEED) -> list[str]:
    """Draw the held-out half, stratified by project and kind.

    Each stratum is shuffled with its own generator, seeded with the seed and the stratum, from
    its cases in name order (as the review's sample is drawn), and half of it is held out. The
    odd case of an odd stratum goes to the held-out part and the tuning part in turn, stratum
    after stratum, so the two parts stay the same size overall.

    Args:
        cases: The golden set.
        seed: The random seed.

    Returns:
        The names of the held-out cases, sorted.
    """
    held: list[str] = []
    extra_held = True
    for (project, kind), names in _strata(cases).items():
        rng = random.Random(f"{seed}:{project}:{kind}")
        rng.shuffle(names)
        half, odd = divmod(len(names), 2)
        held.extend(names[: half + (odd and extra_held)])
        extra_held ^= bool(odd)
    return sorted(held)


def split_problems(cases: Sequence[GoldenCase], split: Split) -> list[str]:
    """Check the recorded split against the cases.

    Args:
        cases: The golden set.
        split: The recorded split.

    Returns:
        One line per held-out name that is no case or is listed twice, and per stratum of the
        drawn cases whose parts differ by more than one case.
    """
    names = {case.name or "" for case in cases}
    held = split.held
    problems = [f"{name}: held out in split.yaml, but no such case" for name in held - names]
    if len(held) != len(split.held_out) + len(split.added):
        problems.append("split.yaml lists a held-out case twice")
    added = set(split.added)
    drawn = [case for case in cases if case.name not in added]
    for (project, kind), members in _strata(drawn).items():
        out = sum(name in held for name in members)
        if abs(len(members) - 2 * out) > 1:
            problems.append(
                f"split.yaml: {project} {kind} has {out} held-out cases of {len(members)}, not half"
            )
    return problems


def part_of(dataset: RetrievalDataset, part: Part, split: Split | None = None) -> RetrievalDataset:
    """Keep one part of the golden set.

    Args:
        dataset: The golden set, or some projects of it.
        part: The part wanted.
        split: The split; the recorded one by default.

    Returns:
        A dataset of that part's cases, in order.
    """
    held = (split or load_split()).held
    return Dataset[Question, Answer, CaseInfo](
        name=f"{dataset.name}:{part}",
        cases=[c for c in dataset.cases if (c.name in held) == (part == "held-out")],
    )
