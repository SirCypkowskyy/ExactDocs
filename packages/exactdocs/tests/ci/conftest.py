"""Fixtures for the tests that run the repository's shell scripts."""

from pathlib import Path

import pytest

from fake_commands import WriteFakeCommands, fake_commands_in


@pytest.fixture
def fake_commands(tmp_path: Path) -> WriteFakeCommands:
    """Fake executables in a directory first on ``PATH``, one copy for every ``tests/ci`` test."""
    return fake_commands_in(tmp_path)
