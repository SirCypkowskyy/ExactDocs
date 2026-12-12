"""The test-server scripts publish each container port on a host port they chose (#817).

Docker 28.0 (GitHub's ubuntu-24.04 image) can't pick a port for ``-p 127.0.0.1::<port>`` once ten
or more containers publish on 0.0.0.0 from the same range: the Python integration job's services
do. So deploy/supabase-test-db.sh, milvus-test-server.sh and libsql-test-server.sh take a free
port from the kernel (deploy/free_ports.py) and pass it. Runs each with a fake ``docker`` that
logs its arguments, fake ``curl`` and ``openssl`` (the libSQL one needs OpenSSL 3, which macOS
lacks), and a ``sleep`` that fails: a readiness check the fakes don't answer fails at once.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
DOCKER = """echo "docker $*" >>"$STATE/log"
[ "$1" != logs ] || echo 'PostgreSQL init process complete'"""


@pytest.mark.parametrize(
    ("script", "ports"),
    [
        ("supabase-test-db.sh", [5432]),
        ("milvus-test-server.sh", [19530, 9091]),
        ("libsql-test-server.sh", [8080]),
    ],
)
def test_each_port_is_published_on_a_port_the_script_chose(
    tmp_path: Path, script: str, ports: list[int]
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in {
        "docker": DOCKER,
        "curl": "exit 0",
        "openssl": "exit 0",
        "sleep": "exit 1",
    }.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    (tmp_path / "log").touch()
    bash = shutil.which("bash")
    assert bash is not None
    result = subprocess.run(
        [bash, str(ROOT / "deploy" / script), "test-server"],
        env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "STATE": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    run = next(
        line
        for line in (tmp_path / "log").read_text(encoding="utf-8").splitlines()
        if " run " in line
    )
    published = {int(c): int(h) for h, c in re.findall(r" -p 127\.0\.0\.1:(\d+):(\d+)", run)}
    assert sorted(published) == sorted(ports), run  # every -p names its host port, none extra
    assert len(set(published.values())) == len(ports)
    assert re.search(
        rf"127\.0\.0\.1:{published[ports[0]]}\b", result.stdout.splitlines()[0]
    )  # its URL
