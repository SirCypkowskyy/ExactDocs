"""Print the packaged usage guide for agents."""

import sys

from exactdocs.bootstrap.constants import SKILL_PATH


def skill() -> None:
    """Print the agent usage skill (SKILL.md) to save as `exactdocs/SKILL.md` in a skills folder."""
    sys.stdout.write(SKILL_PATH.read_text(encoding="utf-8"))
