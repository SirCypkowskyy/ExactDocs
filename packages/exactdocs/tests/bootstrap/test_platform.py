"""Native Windows is refused with one clear line, before anything imports ``fcntl`` (#775)."""

import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys

# A child Python that looks like native Windows: `sys.platform` says so and `fcntl` won't import.
# `importlib.metadata` (for `exactdocs.__version__`) is loaded first: under a fake `win32` its
# `shutil` would reach for `_winapi`, which only a real Windows has.
NATIVE_WINDOWS = (
    "import importlib.metadata, runpy, sys; sys.platform = 'win32'; sys.modules['fcntl'] = None; "
    "runpy.run_module('exactdocs', run_name='__main__')"
)


def test_native_windows_gets_a_message_instead_of_a_traceback() -> None:
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # this Python, a fixed script
        [sys.executable, "-c", NATIVE_WINDOWS],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert done.returncode == 1
    assert "Traceback" not in done.stderr
    assert len(done.stderr.splitlines()) == 1
    assert "WSL2" in done.stderr
    assert "Docker" in done.stderr
