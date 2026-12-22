"""Record the scenes of the walkthrough videos from the real UI and terminal: `just videos-record`.

    uv run python e2e/videos.py [video...] [--grep PATTERN]
    uv run python e2e/videos.py --demo-repository DIR

It uses the server, the stand-ins and the seed of `screenshots.py`, with a new instance for each
video: an empty one for `setup`, one with only the admin for `add-library`, the seeded one for the
rest. `videos.ts` then walks the scenes in Playwright and writes them to
videos/public/recordings/, where the Remotion project (videos/) reads them.

Acme Payments is imported from its public repository on GitHub, DEMO_REPOSITORY, which the second
command writes from the fixture docs repository. It differs from the fixture, which the tests pin:
it has its context7.json at v1.4.0 too, no file that is too large to import and no token that
looks real. Acme Store comes from the stand-in host. The agent adds its
v2.2.0, and v2.3.0 has no docs, so its import fails.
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
DEMO_REPOSITORY = "https://github.com/SirCypkowskyy/acme-payments"
"""`payments_fixture` as a public repository, so the videos show an address that works."""
DEMO_AUTHOR = "Acme Payments <docs@acme.invalid>"
"""Its commits are by this author, whose name GitHub shows on the repository's page."""
DEMO_COMMITS = {
    "v1.4.0": "4d22cd394e6263e23d1c367026655b75d860a8b5",
    "v1.3.0": "4c950dc86f0e80ed3d214a8aa73ff650339ff961",
    "next": "ddf57d9a203d51189c73dfb6a0fc120a10576a34",
}
"""Its refs. The videos show these commits, so they must not change."""
DEMO_LIBRARY = "/sircypkowskyy/acme-payments"
"""The ID ExactDocs gives it."""
SCENES = run.ROOT / "videos/scenes.json"
RECORDINGS = run.ROOT / "videos/public/recordings"
GITHUB = dict.fromkeys(("no_proxy", "NO_PROXY"), "localhost,127.0.0.1,github.com,api.github.com")
"""Lets the server past the proxy of the stand-ins, to the demo repository only."""


DEMO_FILES = Path(__file__).parent / "demo-repository"
"""Pages of a real project, in place of the fixture's files that are there to test the importer."""
TEST_FILES = {
    "v1.3.0": (
        "docs/assets/logo.png",
        "docs/guide/callouts.md",
        "docs/legacy/binary.md",
        "docs/legacy/latin1.md",
        "docs/legacy/undecodable.md",
        "docs/notes.md",
    ),
    "next": ("img/flow.png",),
}
"""The files the demo repository doesn't have, by the commit that adds them."""


def payments_fixture(dest: Path) -> Path:
    """A copy of the fixture docs repository's files, changed for the videos.

    Returns:
        The copy, for `fixture_repo.build`.
    """
    shutil.copytree(fixture_repo.FIXTURE, dest)
    commits = dest / "commits"
    for version, paths in TEST_FILES.items():
        for path in paths:
            (commits / version / path).unlink()
    shutil.copytree(DEMO_FILES, commits, dirs_exist_ok=True)
    config = json.loads((commits / "next/context7.json").read_text(encoding="utf-8"))
    config["projectTitle"] = "Acme Payments"  # as the voice says it
    config["description"] = "Guides and API reference of the Acme Payments SDK."
    for version in ("next", "v1.4.0"):
        text = json.dumps(config, indent=2) + "\n"
        (commits / version / "context7.json").write_text(text, encoding="utf-8")
    history = dest / "history.toml"
    text = re.sub(r"(?m)^generated = .*\n", "", history.read_text(encoding="utf-8"))
    text = re.sub(r"(?m)^author = .*", f'author = "{DEMO_AUTHOR}"', text)
    history.write_text(text, encoding="utf-8")
    for path in commits.rglob("*.md"):
        text = re.sub(rb"sk_test_\w+", b"YOUR_TOKEN", path.read_bytes())
        # Docker Hub has a real account called acme; .invalid never resolves (RFC 2606).
        path.write_bytes(
            re.sub(rb"\bacme/payments:(?=\d)", b"registry.acme.invalid/payments:", text)
        )
    return dest


def demo_repository(dest: Path) -> None:
    """Build DEMO_REPOSITORY at `dest`, with the commits it has on GitHub."""
    with tempfile.TemporaryDirectory() as name:
        fixture_repo.FIXTURE = payments_fixture(Path(name) / "fixture")
        fixture_repo.build(dest)
    for ref, commit in DEMO_COMMITS.items():
        if (built := fixture_repo.git("rev-parse", f"{ref}^{{commit}}", cwd=dest)) != commit:
            sys.exit(
                f"{ref} is {built}, not {commit}: the fixture changed since. Don't publish it."
            )


def prepare(video: str, url: str, tmp: Path, issuer: screenshots.fake_oidc.FakeIssuer) -> str:
    """Bring a new instance to where `video` starts.

    Returns:
        The Cookie header of omar, an admin who works while the admin's pages are filmed.
    """
    if video == "setup":
        return ""
    if video != "add-library":
        # As the second video leaves it.
        screenshots.LIBRARIES["/acme/payments"] = ["v1.4.0", "v1.3.0"]
        only = {"include_paths": ["docs/"], "exclude_paths": ["docs/archive/", "docs/legacy/"]}
        if video == "team":  # as the fourth video leaves it
            screenshots.LIBRARIES["/acme/store"] = ["v2.1.0", "v2.2.0"]
        screenshots.seed(url, tmp, issuer, DEMO_LIBRARY, DEMO_REPOSITORY, only)
    with httpx.Client(base_url=url, trust_env=False, timeout=60) as api:
        admin = {"username": screenshots.ADMIN, "password": screenshots.PASSWORD}
        if video == "add-library":
            api.post("/api/v1/setup", json=admin).raise_for_status()
            return ""
        if video == "team":
            api.post("/api/v1/session", json=admin).raise_for_status()
            api.post("/api/v1/tokens", json={"name": "mcp-claude"}).raise_for_status()
        theo = {**admin, "username": screenshots.USERS[0]}  # a token of someone not the admin
        api.post("/api/v1/session", json=theo).raise_for_status()
        api.post("/api/v1/tokens", json={"name": "Codex"}).raise_for_status()
    omar = screenshots.sign_in_once(url, issuer, "omar")
    return "; ".join(f"{name}={value}" for name, value in omar.items())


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
        store = tmp / "git/acme/store"
        screenshots.store_repo(store)
        screenshots.release_store(store, "2.2.0")
        fixture_repo.git("rm", "-rq", "doc", cwd=store)
        screenshots.release_store(store, "2.3.0")
        # The terminal and the agent use the address the videos show.
        port = 3000 if video == "connect-agent" else None
        with (
            screenshots.stage(tmp) as (server_env, issuer),
            run.exactdocs(run.server_command(), tmp / "data", server_env | GITHUB, port) as url,
        ):
            started = datetime.now(UTC).isoformat()
            omar = prepare(video, url, tmp, issuer)
            env = {
                **os.environ,
                "EXACTDOCS_URL": url,
                "SHOP_FOLDER": str(shop),
                "OMAR_COOKIE": omar,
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
    parser.add_argument(
        "--demo-repository", type=Path, metavar="DIR", help="write the demo repository, and stop"
    )
    args = parser.parse_args()
    if args.demo_repository:
        demo_repository(args.demo_repository)
        return 0
    if unknown := set(args.videos) - set(known):
        parser.error(f"no such video: {', '.join(sorted(unknown))}")
    return max(record(video, args.grep) for video in args.videos or known)


if __name__ == "__main__":
    sys.exit(main())
