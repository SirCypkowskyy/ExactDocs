"""The retrieval grid workflow's shards cover every cell, run each default once, pull bge-base."""

from pathlib import Path

import yaml

from retrieval_eval.grid import GRID_FILE, load_grid
from retrieval_eval.grid_cli import picked_cells

ROOT = Path(__file__).resolve().parents[4]
WORKFLOW = ROOT / ".github" / "workflows" / "retrieval-grid.yml"
BASE = "BAAI/bge-base-en-v1.5"
HOSTED = {"hybrid:hosted@default"}
"""Left to the merge job, which records it as skipped: the workflow calls no hosted provider."""


def _shards() -> dict[str, tuple[set[str], list[str]]]:
    """Each shard's cells, picked as its job does (``--without-defaults``), and its models."""
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["shard"]
    run = next(step["run"] for step in job["steps"] if step.get("name") == "Grid cells")
    assert "--without-defaults" in run
    grid = load_grid(GRID_FILE)
    return {
        s["shard"]: (
            {c.name for c in picked_cells(grid, s["cells"], defaults=False).cells},
            s.get("models", "").split(),
        )
        for s in job["strategy"]["matrix"]["include"]
    }


def test_every_cell_is_in_a_shard_and_each_default_in_exactly_one() -> None:
    shards = _shards()
    grid = load_grid(GRID_FILE)

    covered = set().union(*(cells for cells, _ in shards.values()))
    assert covered == {c.name for c in grid.cells} - HOSTED
    for default in set(grid.defaults.values()):
        assert sum(default in cells for cells, _ in shards.values()) == 1, default


def test_a_shard_with_a_bge_base_cell_pulls_bge_base_and_no_other_does() -> None:
    for name, (cells, models) in _shards().items():
        assert (BASE in models) == any("bge-base" in c for c in cells), name
