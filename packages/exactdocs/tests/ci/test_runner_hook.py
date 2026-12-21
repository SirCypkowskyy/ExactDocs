"""The runners' job-started hook prunes caches only when the disk is full, in two stages.

Runs deploy/runners/job-started.sh with fake ``df``, ``docker``, ``runuser`` and ``uv`` that log
their arguments. See deploy/runners/README.md.
"""

import shutil
import subprocess
from pathlib import Path

from fake_commands import WriteFakeCommands

ROOT = Path(__file__).resolve().parents[4]
HOOK = ROOT / "deploy" / "runners" / "job-started.sh"
DF = """if [ "$*" = "--output=pcent /" ]; then printf 'Use%%\\n %s%%\\n' "$(cat "$STATE/pcent")"
else printf 'Avail\\n 1000M\\n'; fi"""
DOCKER = """echo "docker $*" >>"$STATE/log"
[ "docker $*" != "${DROP_AFTER:-}" ] || echo 70 >"$STATE/pcent\""""
RUNUSER = 'echo "runuser $1 $2" >>"$STATE/log"; shift 3; exec "$@"'
UV = 'echo "uv $* UV_CACHE_DIR=$UV_CACHE_DIR HOME=$HOME in $(pwd)" >>"$STATE/log"'
AGED = ["docker builder prune -af --filter until=72h", "docker image prune -af --filter until=72h"]
UV_PRUNE = [
    "runuser -u runner",
    "uv --no-config cache prune --ci UV_CACHE_DIR=HOME/.cache/uv HOME=HOME in /",
]
ALL = ["docker builder prune -af", "docker image prune -af"]


def _run(
    tmp_path: Path,
    fake_commands: WriteFakeCommands,
    pcent: int,
    drop_after: str = "",
    uv: bool = True,
) -> list[str]:
    home, tools = tmp_path / "home", tmp_path / "tool"
    commands = fake_commands({"df": DF, "docker": DOCKER, "runuser": RUNUSER}, rest="/usr/bin:/bin")
    if uv:  # where setup-uv puts it, off PATH
        fake_commands({"uv": UV}, directory=tools / "uv" / "0.1.0" / "aarch64")
    (home / ".cache" / "uv").mkdir(parents=True)
    (home / ".cache" / "trivy").mkdir(parents=True)
    (tmp_path / "pcent").write_text(str(pcent), encoding="utf-8")
    (tmp_path / "log").touch()
    bash = shutil.which("bash")
    assert bash is not None
    result = subprocess.run(
        [bash, str(HOOK)],
        env={
            "PATH": commands.path,
            "STATE": str(tmp_path),
            "DROP_AFTER": drop_after,
            "RUNNER_HOME": str(home),
            "TOOL_CACHE": str(tools),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    log = (tmp_path / "log").read_text(encoding="utf-8").replace(str(home), "HOME")
    return [line for line in log.splitlines() if not line.startswith(("docker ps", "docker vol"))]


def test_below_the_threshold_nothing_is_pruned(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    assert _run(tmp_path, fake_commands, 79) == []
    assert (tmp_path / "home" / ".cache" / "trivy").exists()


def test_the_age_based_pass_and_uv_prune_can_be_enough(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    assert _run(tmp_path, fake_commands, 85, drop_after=AGED[0]) == [*AGED, *UV_PRUNE]
    assert (tmp_path / "home" / ".cache" / "trivy").exists()


def test_a_disk_still_full_loses_all_unused_images_and_the_trivy_cache(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    assert _run(tmp_path, fake_commands, 85) == [*AGED, *UV_PRUNE, *ALL]
    assert not (tmp_path / "home" / ".cache" / "trivy").exists()


def test_without_uv_the_uv_cache_is_removed(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    assert _run(tmp_path, fake_commands, 85, drop_after=AGED[0], uv=False) == AGED
    assert not (tmp_path / "home" / ".cache" / "uv").exists()
