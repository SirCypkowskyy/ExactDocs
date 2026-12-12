r"""Set each reranker's weak-match threshold from its recorded scores (#747).

A reranked search says its best match is weak when its best score is under the reranker's
threshold (``WEAK_MATCH_BELOW`` in ``exactdocs.retrieval.constants``). The threshold is chosen on
the golden set's tuning part: the highest one, floored to two decimals, under which at most 10% of
the answerable questions fall. It is then tested on the held-out part: the share of unanswerable
questions it flags (hits) and of answerable ones (false alarms).

It reads the scores ``variant_scores.py`` wrote and the candidates of ``just retrieval-variants
--candidates``, and takes each case's best score over its first ``--depth`` candidates (the
default search reranks 32)::

    just retrieval-variants --offline --only none --candidates candidates.json
    uv run python packages/exactdocs/evals/weak_match.py candidates.json \\
        packages/exactdocs/evals/results/variant-scores/gte-modernbert-base.json

See docs/decisions/weak-match.md.
"""

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path
from typing import Final

KEEP: Final[float] = 0.9
"""The share of the tuning part's answerable questions a threshold must not flag."""


def threshold(answerable: Sequence[float], keep: float = KEEP) -> float:
    """Choose the highest threshold, floored to two decimals, that flags few answerable questions.

    Args:
        answerable: The best score of each answerable question.
        keep: The share of them that must not fall under it.

    Returns:
        The threshold: a best score under it is weak.
    """
    ordered = sorted(answerable)
    return math.floor(ordered[int(len(ordered) * (1 - keep))] * 100) / 100


def flagged(best: Sequence[float], below: float) -> float:
    """Share of questions whose best score falls under a threshold.

    Args:
        best: The best score of each question.
        below: The threshold.

    Returns:
        The share, 0 to 1.
    """
    return sum(score < below for score in best) / len(best)


def _part(
    best: Mapping[str, float],
    unanswerable: set[str],
    held: set[str],
    *,
    held_out: bool,
    unanswered: bool,
) -> list[float]:
    """Pick the best scores of one part's answerable or unanswerable questions.

    Args:
        best: Each question's best score, by case name.
        unanswerable: The unanswerable cases.
        held: The held-out cases.
        held_out: The held-out part, else the tuning part.
        unanswered: The unanswerable questions, else the answerable ones.

    Returns:
        Their best scores.
    """
    return [
        s for n, s in best.items() if (n in held) == held_out and (n in unanswerable) == unanswered
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Print each scores file's threshold and its rates on both parts.

    Args:
        argv: The arguments; ``sys.argv`` by default.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(prog="weak-match", description=__doc__)
    parser.add_argument("candidates", type=Path, help="what --candidates wrote")
    parser.add_argument("scores", type=Path, nargs="+", help="scores files of variant_scores.py")
    parser.add_argument("--depth", type=int, default=32, help="candidates a search reranks")
    args = parser.parse_args(argv)
    # The golden set's loader needs the test-support directory, as in run_retrieval_variants.py.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests" / "fixtures"))
    golden = import_module("retrieval_eval.golden")
    held = set(import_module("retrieval_eval.golden_split").load_split().held_out)
    cases = golden.load_golden().cases
    names = [c.name or "" for c in cases]
    unanswerable = {
        c.name or "" for c in cases if c.metadata and c.metadata.kind == golden.UNANSWERABLE
    }
    first = {
        c["name"]: [x["chunk_id"] for x in c["candidates"][: args.depth]]
        for c in json.loads(args.candidates.read_text("utf-8"))
    }
    for path in args.scores:
        said = json.loads(path.read_text("utf-8"))["scores"]
        best = {name: max(said[name][i] for i in first[name] if i in said[name]) for name in names}
        below = threshold(_part(best, unanswerable, held, held_out=False, unanswered=False))
        # Tuning hits, tuning false alarms, held-out hits, held-out false alarms.
        rates = [
            f"{flagged(_part(best, unanswerable, held, held_out=h, unanswered=u), below):.1%}"
            for h in (False, True)
            for u in (True, False)
        ]
        sys.stdout.write(
            f"{path.stem}: under {below:g}; tuning hits {rates[0]}, false alarms {rates[1]}; "
            f"held-out hits {rates[2]}, false alarms {rates[3]}\n"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
