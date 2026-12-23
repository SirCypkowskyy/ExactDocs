"""Why the default search did not put an answer first, case by case (#732).

``golden/failures.yaml`` names one cause, from a fixed list, for every answerable golden case
whose first result did not answer it in the run it names (BM25 at ``default``). A person or an
agent reads the case, the sections it expects and what ranked above them, and writes the cause;
this module checks the file against the golden set and counts the causes per question kind and
project for docs/benchmark/retrieval/failures.md.
"""

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import yaml
from pydantic import BaseModel, ConfigDict

from retrieval_eval.evaluators import RECALL_AT
from retrieval_eval.golden import GOLDEN_DIR, GoldenCase
from retrieval_eval.retrieval_bench import ConfigResult, Row, metrics_of

FAILURES_FILE: Final[Path] = GOLDEN_DIR / "failures.yaml"
"""The recorded reading."""
MISS_AT: Final[int] = RECALL_AT[1]
"""A case whose first answering result is past this rank, or absent, is a miss (recall@5)."""
IDENTIFIER: Final[re.Pattern[str]] = re.compile(
    r"`|[a-z][A-Z]|[A-Za-z0-9]_[A-Za-z0-9]|\b_\w|[A-Za-z_]\w*\.[A-Za-z_]\w|\w\(|(?<!\w)(?:--|@)\w"
)
"""What marks a question as holding an identifier: backticks, a capital inside a word
(``useQuery``, ``TypedDict``), an underscore in or before a name, a dotted name, a call
(``require()``), a flag (``--inspect``) or a decorator (``@validator``). ``Node.js`` and
``macOS`` count too: the rule reads spelling, not meaning."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


class FailedCase(_Model):
    """One case whose first result did not answer it, and why."""

    case: str
    """The case's name."""
    rank: int | None
    """The rank of the first result that answered it in the run; None: none of the ten did."""
    cause: str
    """One key of ``Failures.causes``."""
    note: str
    """What ranked above the answer, or what the question and the section say differently."""

    @property
    def missed(self) -> bool:
        """Whether no result answered within ``MISS_AT`` (a miss at recall@5)."""
        return self.rank is None or self.rank > MISS_AT


class Failures(_Model):
    """The recorded reading of one run."""

    run: dict[str, str]
    """The run read: its ``configuration``, ``chunking``, the ``golden`` fingerprint and the
    ``report`` that holds it."""
    causes: dict[str, str]
    """The fixed list of causes: what each key means."""
    cases: list[FailedCase]
    """Every answerable case of the run whose rank is not 1."""


def load_failures(path: Path = FAILURES_FILE) -> Failures:
    """Read the recorded reading.

    Args:
        path: The YAML file.

    Returns:
        The reading.
    """
    return Failures.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def failure_problems(failures: Failures, cases: Sequence[GoldenCase]) -> list[str]:
    """Check the reading against the golden set.

    Args:
        failures: The reading.
        cases: The golden set.

    Returns:
        One line per entry that names no answerable case, names a case twice, or gives a cause
        outside the list.
    """
    answerable = {c.name for c in cases if c.expected_output and c.expected_output.hits}
    problems = []
    seen: set[str] = set()
    for entry in failures.cases:
        if entry.case not in answerable:
            problems.append(f"{entry.case}: in failures.yaml, but no answerable case")
        if entry.case in seen:
            problems.append(f"{entry.case}: in failures.yaml twice")
        seen.add(entry.case)
        if entry.cause not in failures.causes:
            problems.append(f"{entry.case}: cause {entry.cause!r} is not in the list")
    return problems


def run_problems(failures: Failures, result: ConfigResult) -> list[str]:
    """Check the reading covers the run it names: every case not answered first, at its rank.

    Args:
        failures: The reading.
        result: The run's result, with its rows.

    Returns:
        One line per case of the run that is missing, is not a failure, or has another rank.
    """
    read = {entry.case: entry.rank for entry in failures.cases}
    ranks = {row.case: row.rank for row in result.rows if row.answerable and row.rank != 1}
    problems = [
        f"{case}: not first in the run, but not in failures.yaml"
        for case in ranks.keys() - read.keys()
    ]
    problems += [
        f"{case}: in failures.yaml, but first in the run" for case in read.keys() - ranks.keys()
    ]
    problems += [
        f"{case}: rank {read[case]} in failures.yaml, {ranks[case]} in the run"
        for case in read.keys() & ranks.keys()
        if read[case] != ranks[case]
    ]
    return sorted(problems)


def has_identifier(query: str) -> bool:
    """Tell whether a question holds an identifier, by its spelling (``IDENTIFIER``).

    Args:
        query: The question.

    Returns:
        True when it does; False for a question in plain language.
    """
    return IDENTIFIER.search(query) is not None


def _counts(
    title: str, columns: Sequence[str], count: Counter[tuple[str, str]], causes: Sequence[str]
) -> list[str]:
    """Render one table of causes against a set of columns.

    Args:
        title: The first column's heading.
        columns: The other columns.
        count: Cases per ``(cause, column)``.
        causes: The causes, in the list's order.

    Returns:
        The table's lines; a cause with no case is left out.
    """
    lines = [
        f"| {title} | " + " | ".join(columns) + " | all |",
        "|---|" + "---:|" * (len(columns) + 1),
    ]
    for cause in causes:
        row = [count[cause, column] for column in columns]
        if sum(row):
            cells = " | ".join(str(n) if n else "" for n in row)
            lines.append(f"| `{cause}` | {cells} | {sum(row)} |")
    totals = [sum(count[cause, column] for cause in causes) for column in columns]
    lines.append("| all | " + " | ".join(map(str, totals)) + f" | {sum(totals)} |")
    return lines


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.1f}%"


def wording_table(rows: Sequence[Row], cases: Sequence[GoldenCase]) -> list[str]:
    """Render the run's metrics by whether the question holds an identifier.

    Args:
        rows: The run's rows.
        cases: The golden set.

    Returns:
        The table's lines.
    """
    tagged = {c.name: has_identifier(c.inputs.query) for c in cases}
    lines = [
        "| Question | answerable cases | recall@1 | recall@5 | MRR | within 1,000 tokens |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for label, wanted in (("holds an identifier", True), ("plain language", False)):
        part = [row for row in rows if tagged.get(row.case) is wanted]
        m = metrics_of(part)
        lines.append(
            f"| {label} | {m.answerable} | {_pct(m.recall_at_1)} | {_pct(m.recall_at_5)} "
            f"| {m.mrr:.3f} | {_pct(m.recall_at_1k_tokens)} |"
        )
    return lines


def failures_block(failures: Failures, cases: Sequence[GoldenCase], result: ConfigResult) -> str:
    """Render the reading: the causes, their counts per kind and project, and every case.

    Args:
        failures: The reading.
        cases: The golden set.
        result: The run read (BM25 at ``default``, in ``results/retrieval-failures.json``).

    Returns:
        The Markdown.

    Raises:
        ValueError: The reading does not match the golden set or the run.
    """
    if problems := failure_problems(failures, cases) + run_problems(failures, result):
        raise ValueError("; ".join(problems))
    by_name = {c.name: c for c in cases}
    kind = {name: (c.metadata.kind if c.metadata else "") for name, c in by_name.items()}
    project = {name: c.inputs.project or "" for name, c in by_name.items()}
    causes = list(failures.causes)
    outcome = Counter(
        (e.cause, "miss at 5" if e.missed else "found, not first") for e in failures.cases
    )
    per_kind = Counter((e.cause, kind[e.case]) for e in failures.cases)
    per_project = Counter((e.cause, project[e.case]) for e in failures.cases)
    lines = ["| Cause | What it means |", "|---|---|"]
    lines += [f"| `{key}` | {meaning} |" for key, meaning in failures.causes.items()]
    lines += ["", *_counts("Cause", ["miss at 5", "found, not first"], outcome, causes)]
    lines += [
        "",
        *_counts("Cause", sorted({kind[e.case] for e in failures.cases}), per_kind, causes),
    ]
    lines += [
        "",
        *_counts("Cause", sorted({project[e.case] for e in failures.cases}), per_project, causes),
    ]
    lines += ["", *wording_table(result.rows, cases)]
    lines += [
        "",
        "| Case | Kind | Rank | Cause | What ranked above, or what differs |",
        "|---|---|---:|---|---|",
    ]
    for entry in sorted(failures.cases, key=lambda e: (causes.index(e.cause), e.case)):
        lines.append(
            f"| {entry.case.replace('|', '\\|')} | `{kind[entry.case]}` | {entry.rank or '-'} "
            f"| `{entry.cause}` | {entry.note.replace('|', '\\|')} |"
        )
    return "\n".join(lines)
