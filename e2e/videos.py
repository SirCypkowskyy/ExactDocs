"""Record the scenes of the walkthrough videos from the real UI and terminal: `just videos-record`.

    uv run python e2e/videos.py [video...] [--grep PATTERN]

It uses the server, the stand-ins and the seed of `screenshots.py`, with a new instance for each
video: an empty one for `setup`, one with only the admin for `add-library`, the seeded one for the
rest. `videos.ts` then walks the scenes in Playwright and writes them to
videos/public/recordings/, where the Remotion project (videos/) reads them.

The repositories differ from the screenshots' in ways only the videos need, so the fixtures the
tests pin stay as they are: Acme Payments has its context7.json at v1.4.0 too, no file that is too
large to import and no token that looks real, and Acme Store has a v2.2.0 that is not imported.
"""

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import run
import screenshots

fixture_repo = screenshots.fixture_repo
SCENES = run.ROOT / "videos/scenes.json"
RECORDINGS = run.ROOT / "videos/public/recordings"


def payments_fixture(dest: Path) -> Path:
    """A copy of the fixture docs repository's files, changed for the videos.

    Returns:
        The copy, for `fixture_repo.build`.
    """
    shutil.copytree(fixture_repo.FIXTURE, dest)
    commits = dest / "commits"
    config = json.loads((commits / "next/context7.json").read_text(encoding="utf-8"))
    config["projectTitle"] = "Acme Payments"  # as the voice says it
    config["description"] = "Guides and API reference of the Acme Payments SDK."
    for version in ("next", "v1.4.0"):
        (commits / version / "context7.json").write_text(json.dumps(config), encoding="utf-8")
    history = dest / "history.toml"
    lines = history.read_text(encoding="utf-8").splitlines(keepends=True)
    history.write_text(
        "".join(line for line in lines if not line.startswith("generated =")), encoding="utf-8"
    )
    for path in commits.rglob("*.md"):
        text = path.read_bytes()
        path.write_bytes(re.sub(rb"sk_test_\w+", b"YOUR_TOKEN", text))
    return dest


def prepare(video: str, url: str, tmp: Path, issuer: screenshots.fake_oidc.FakeIssuer) -> None:
    """Bring a new instance to where `video` starts."""
    if video == "setup":
        return
    if video != "add-library":
        screenshots.seed(url, tmp, issuer)
    with httpx.Client(base_url=url, trust_env=False, timeout=60) as api:
        admin = {"username": screenshots.ADMIN, "password": screenshots.PASSWORD}
        if video == "add-library":
            api.post("/api/v1/setup", json=admin).raise_for_status()
        else:  # a token of someone who is not the admin
            theo = {**admin, "username": screenshots.USERS[0]}
            api.post("/api/v1/session", json=theo).raise_for_status()
            api.post("/api/v1/tokens", json={"name": "Codex"}).raise_for_status()


def record(video: str, grep: str) -> int:
    """Record the scenes of `video` on an instance of its own: all, or those `grep` matches.

    Returns:
        Playwright's exit code.
    """
    if not grep:  # a skipped scene must not keep its old recording
        shutil.rmtree(RECORDINGS / video, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="exactdocs-videos-") as name:
        tmp = Path(name)
        shop = tmp / "acme-shop"  # where the terminal scenes run; it gets a token
        shop.mkdir()
        fixture_repo.FIXTURE, original = payments_fixture(tmp / "fixture"), fixture_repo.FIXTURE
        try:
            fixture_repo.build(tmp / "git/acme/payments")
        finally:
            fixture_repo.FIXTURE = original
        screenshots.store_repo(tmp / "git/acme/store")
        screenshots.release_store(tmp / "git/acme/store", "2.2.0")
        # The terminal and the agent use the address the videos show.
        port = 3000 if video == "connect-agent" else None
        with (
            screenshots.stage(tmp) as (server_env, issuer),
            run.exactdocs(run.server_command(), tmp / "data", server_env, port) as url,
        ):
            started = datetime.now(UTC).isoformat()
            prepare(video, url, tmp, issuer)
            env = {
                **os.environ,
                "EXACTDOCS_URL": url,
                "SHOP_FOLDER": str(shop),
                "SHOTS_USER": screenshots.ADMIN,
                "SHOTS_PASSWORD": screenshots.PASSWORD,
                "SHOTS_STARTED_AT": started,
                "SHOTS_SEEDED_AT": screenshots.SEEDED_AT,
            }
            scenes = f"(?=.*{video} [0-9])(?=.*{grep})"
            return run.playwright(["--config", "videos.config.ts", "--grep", scenes], env)


def main() -> int:
    known = [video["id"] for video in json.loads(SCENES.read_text(encoding="utf-8"))["videos"]]
    parser = argparse.ArgumentParser()
    parser.add_argument("videos", nargs="*", metavar="video", help=f"one of {', '.join(known)}")
    parser.add_argument("--grep", default="", help="only the tests of videos.ts that match")
    args = parser.parse_args()
    if unknown := set(args.videos) - set(known):
        parser.error(f"no such video: {', '.join(sorted(unknown))}")
    return max(record(video, args.grep) for video in args.videos or known)


if __name__ == "__main__":
    sys.exit(main())
