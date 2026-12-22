"""The recorder and the browser test never seed a server that isn't theirs (e2e/run.py, #988)."""

import http.server
import subprocess
import sys
import threading
from collections.abc import Generator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "e2e"))
import run  # ruff: ignore[module-import-not-at-top-of-file]  (e2e/ is not a package)


@pytest.fixture
def other_server() -> Generator[int]:
    """The port of a server that is healthy, whatever it is asked."""

    class Healthy(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()

    with http.server.HTTPServer(("127.0.0.1", 0), Healthy) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_port
        server.shutdown()


def test_a_taken_port_stops_the_run_before_anything_starts(
    other_server: int, tmp_path: Path
) -> None:
    command = [sys.executable, "-c", f"open({str(tmp_path / 'started')!r}, 'w')"]
    with (
        pytest.raises(SystemExit, match=f"port {other_server}"),
        run.exactdocs(command, tmp_path, port=other_server),
    ):
        pytest.fail("the other server was taken for ours")
    assert not (tmp_path / "started").exists()


def test_a_server_that_has_exited_is_not_healthy(other_server: int) -> None:
    server = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])
    server.wait()
    with pytest.raises(SystemExit, match="exited early with 3"):
        run.wait_healthy(f"http://127.0.0.1:{other_server}", server)
