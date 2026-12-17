"""The load benchmark's corpus: synthetic Markdown docs, written as git repositories and imported.

Everything is drawn from one seed, so the same ``CorpusSpec`` gives the same files, commits,
chunks and queries on every machine. Each library is a git repository with one tag per version;
each version holds ``articles`` articles of ``sections`` ``##`` sections each, in words drawn from
a Zipf-like vocabulary (a few words are common, most are rare, as in real docs). From one version
to the next about ``change_share`` of the articles change one section, so versions share most of
their chunks, as a real project's releases do.

The repositories are imported with the real importer (``fixture_import.importer``) into the
database the servers will use, under the default chunking: every ``##`` starts a chunk.
"""

import hashlib
import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.catalog.dtos import CreateLibraryCommand
from exactdocs.catalog.models import HostKind
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job, JobId, RefKind
from exactdocs.retrieval.adapters.driven.sqlite import chunks, manifest_chunks
from exactdocs.retrieval.use_cases import NoModelRoles
from exactdocs_kernel import SystemClock
from fixture_import import importer
from fixture_repo import git

OWNER: Final[str] = "bench"
"""Every library's owner: ``/bench/lib-01`` ..."""
SYLLABLES: Final[tuple[str, ...]] = (
    "ka", "ri", "to", "mel", "san", "dor", "vi", "lex", "pa", "nu", "qua", "zen", "fio", "ber",
    "gal", "hun", "jo", "kre", "lum", "mor", "nex", "ost", "pri", "rux", "sil", "tav", "ur",
    "vel", "wy", "xan", "yor", "zul",
)  # fmt: skip
"""The syllables the vocabulary's words are made of."""
AUTHOR: Final[str] = "Load Bench"
EMAIL: Final[str] = "load-bench@example.com"
"""The commits' author and e-mail, fixed so every SHA is reproducible."""
CODE_EVERY: Final[int] = 4
"""Every fourth section ends with a code block."""


class CorpusSpec(BaseModel):
    """The corpus's size and seed: the same spec gives the same corpus."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    libraries: int = Field(default=8, ge=1, le=99)
    """Libraries, ``/bench/lib-01`` ..."""
    versions: int = Field(default=5, ge=1, le=50)
    """Tagged versions per library, ``v1.0.0`` ..."""
    articles: int = Field(default=100, ge=1)
    """Articles per version."""
    sections: int = Field(default=10, ge=1)
    """``##`` sections per article: each one is a chunk."""
    words: int = Field(default=80, ge=5)
    """Words per section."""
    vocabulary: int = Field(default=20_000, ge=100)
    """Distinct words the text is drawn from."""
    change_share: float = Field(default=0.2, ge=0.0, le=1.0)
    """Share of the articles that change one section from one version to the next."""
    queries: int = Field(default=400, ge=1)
    """Distinct queries the load draws from, in turn."""
    seed: int = 699
    """The seed of every draw."""


class CorpusSize(BaseModel):
    """What the import stored, counted in the database."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    libraries: int
    """Libraries."""
    versions: int
    """Versions, over every library."""
    articles: int
    """Articles per version."""
    chunks_per_version: int
    """Chunks a search of one version ranks among (the mean over versions)."""
    chunk_rows: int
    """Distinct chunks stored: the full-text index's rows (versions share unchanged articles')."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Query:
    """One search: a library, an exact version and the words to look for."""

    library: str
    """``/bench/lib-01``."""
    ref: str
    """``v1.0.0``."""
    text: str
    """The words, taken from a section of that version."""


def library_id(index: int) -> str:
    """The ID of the ``index``-th library (from 0).

    Returns:
        ``/bench/lib-01`` for 0.
    """
    return f"/{OWNER}/lib-{index + 1:02d}"


def version_name(index: int) -> str:
    """The tag of the ``index``-th version (from 0).

    Returns:
        ``v1.0.0`` for 0.
    """
    return f"v1.{index}.0"


def _rng(spec: CorpusSpec, *parts: object) -> random.Random:
    """A generator seeded by the spec's seed and ``parts``, so each draw is independent.

    Returns:
        The generator.
    """
    key = "/".join(str(p) for p in (spec.seed, *parts))
    return random.Random(hashlib.sha256(key.encode()).digest())


def vocabulary(spec: CorpusSpec) -> list[str]:
    """The spec's distinct words, most frequent first.

    Returns:
        ``spec.vocabulary`` words of two to four syllables.
    """
    rng = _rng(spec, "vocabulary")
    words: dict[str, None] = {}
    while len(words) < spec.vocabulary:
        words["".join(rng.choice(SYLLABLES) for _ in range(rng.randint(2, 4)))] = None
    return list(words)


def _weights(size: int) -> list[float]:
    """Cumulative Zipf weights (1/rank) of a vocabulary of ``size`` words.

    Returns:
        The cumulative weights, for ``random.choices``.
    """
    return list(accumulate(1.0 / (rank + 1) for rank in range(size)))


@dataclass(frozen=True, slots=True)
class _Words:
    words: list[str]
    weights: list[float]

    def draw(self, rng: random.Random, n: int) -> list[str]:
        return rng.choices(self.words, cum_weights=self.weights, k=n)


def section_revision(
    spec: CorpusSpec, library: int, article: int, section: int, version: int
) -> int:
    """How many times a section was rewritten up to a version (0: as in the first version).

    From one version to the next, an article changes with probability ``change_share``, and
    then one of its sections, drawn at random, is rewritten.

    Returns:
        The count: a section's text is drawn from it, so it stays the same until rewritten.
    """
    count = 0
    for v in range(1, version + 1):
        rng = _rng(spec, "change", library, article, v)
        if rng.random() < spec.change_share and rng.randrange(spec.sections) == section:
            count += 1
    return count


def section_text(
    spec: CorpusSpec, words: _Words, library: int, article: int, section: int, revision: int
) -> str:
    """The body of one section at one revision.

    Returns:
        A paragraph of ``spec.words`` words; every fourth section also has a code block.
    """
    rng = _rng(spec, "section", library, article, section, revision)
    drawn = words.draw(rng, spec.words)
    text = " ".join(drawn).capitalize() + "."
    if section % CODE_EVERY == CODE_EVERY - 1:
        name, value = words.draw(rng, 2)
        text += f"\n\n```python\nsettings.{name} = {value!r}\n```"
    return text


def article_markdown(
    spec: CorpusSpec, words: _Words, library: int, article: int, version: int
) -> str:
    """An article as it is at a version.

    Returns:
        The Markdown: a title and ``spec.sections`` sections.
    """
    title_rng = _rng(spec, "title", library, article)
    title = " ".join(words.draw(title_rng, 3)).title()
    parts = [f"# {title}\n"]
    for section in range(spec.sections):
        heading = " ".join(words.draw(_rng(spec, "heading", library, article, section), 2))
        revision = section_revision(spec, library, article, section, version)
        body = section_text(spec, words, library, article, section, revision)
        parts.append(f"## {heading.capitalize()}\n\n{body}\n")
    return "\n".join(parts)


def write_library(spec: CorpusSpec, words: _Words, library: int, dest: Path) -> Path:
    """Write one library's repository: a commit and a tag per version.

    Args:
        spec: The corpus.
        words: Its vocabulary.
        library: The library's index (from 0).
        dest: The directory to create it in.

    Returns:
        The repository.
    """
    dest.mkdir(parents=True)
    git("init", "-q", "-b", "main", "--template=", str(dest))
    docs = dest / "docs"
    docs.mkdir()
    for version in range(spec.versions):
        for article in range(spec.articles):
            text = article_markdown(spec, words, library, article, version)
            (docs / f"topic-{article + 1:03d}.md").write_text(text, encoding="utf-8")
        git("add", "-A", cwd=dest)
        name = version_name(version)
        date = f"2026-01-{version + 1:02d}T12:00:00+00:00"
        git(
            "commit", "-q", "--no-verify", "--allow-empty", "-m", name, cwd=dest,
            GIT_AUTHOR_NAME=AUTHOR, GIT_AUTHOR_EMAIL=EMAIL, GIT_AUTHOR_DATE=date,
            GIT_COMMITTER_NAME=AUTHOR, GIT_COMMITTER_EMAIL=EMAIL, GIT_COMMITTER_DATE=date,
        )  # fmt: skip
        git("tag", name, cwd=dest)
    return dest


def write_corpus(spec: CorpusSpec, root: Path) -> list[Path]:
    """Write every library's repository under ``root`` (a new or empty directory).

    Returns:
        The repositories, in library order.
    """
    vocab = vocabulary(spec)
    words = _Words(vocab, _weights(len(vocab)))
    return [
        write_library(spec, words, i, root / OWNER / library_id(i).rsplit("/", 1)[1])
        for i in range(spec.libraries)
    ]


def _query_words(text: str, rank: dict[str, int], rng: random.Random) -> list[str]:
    """A section's rarest word, then one or two more drawn as often as they occur in it.

    Returns:
        Two or three distinct words (fewer only if the section has fewer).
    """
    tokens = [w.strip(".").lower() for w in text.split("\n", 1)[0].split()]
    rarest = max(tokens, key=rank.__getitem__)
    others = [w for w in tokens if w != rarest]
    wanted = 1 + min(rng.randint(1, 2), len(set(others)))
    picked = [rarest]
    while len(picked) < wanted:
        if (word := rng.choice(others)) not in picked:
            picked.append(word)
    return picked


def queries(spec: CorpusSpec) -> list[Query]:
    """The queries the load sends, in turn: two or three words of a section of one version.

    The words come from one section as that version holds it: its rarest word, then one or two
    more drawn as often as they occur there, so a common word is usual. Every query matches in
    the version it names, and most match many chunks (the commonest words are in nearly every
    section), as an agent's question with "how" or "the" in it does.

    Returns:
        ``spec.queries`` queries.
    """
    vocab = vocabulary(spec)
    words = _Words(vocab, _weights(len(vocab)))
    rank = {w: i for i, w in enumerate(vocab)}
    rng = _rng(spec, "queries")
    out = []
    for _ in range(spec.queries):
        library, version = rng.randrange(spec.libraries), rng.randrange(spec.versions)
        article, section = rng.randrange(spec.articles), rng.randrange(spec.sections)
        revision = section_revision(spec, library, article, section, version)
        text = section_text(spec, words, library, article, section, revision)
        out.append(
            Query(
                library=library_id(library),
                ref=version_name(version),
                text=" ".join(_query_words(text, rank, rng)),
            )
        )
    return out


class _Progress:
    async def report(self, *, done: int, total: int) -> None: ...

    async def problem(self, path: str, code: object, reason: str) -> None: ...

    async def chunking(self, *, chunked: int, reused: int) -> None: ...

    async def parsing(self, *, parsed: int, taken: int) -> None: ...


async def import_corpus(spec: CorpusSpec, repos: Sequence[Path], settings: Settings) -> CorpusSize:
    """Import every library and version into the database ``settings`` name, then count it.

    Args:
        spec: The corpus.
        repos: Its repositories, in library order (``write_corpus``).
        settings: The instance's settings (its data directory and database).

    Returns:
        What was stored.
    """
    container = Container.build(
        settings,
        retrieval=RetrievalStandIns(model_roles=NoModelRoles()),
    )
    async with container.running(jobs=False):
        run = importer(container)
        for i, repo in enumerate(repos):
            library = library_id(i)
            await container.catalog.create_library(
                CreateLibraryCommand(
                    id=library,
                    title=f"Bench library {i + 1}",
                    source_url=repo.as_uri(),
                    host=HostKind.GIT,
                    default_branch="main",
                    include_paths=["docs/"],
                )
            )
            for v in range(spec.versions):
                ref = version_name(v)
                sha = git("rev-parse", f"{ref}^{{commit}}", cwd=repo)
                job = Job.queued(
                    job_id=JobId(f"load-bench-{i}-{v}"),
                    kind=JobKind.IMPORT,
                    library=library,
                    version=ref,
                    commit_sha=sha,
                    ref_kind=RefKind.TAG,
                    now=SystemClock().now(),
                )
                await run(job, _Progress())
        async with container.engine.connect() as connection:
            rows = (await connection.execute(select(func.count()).select_from(chunks))).scalar()
            per_version = (
                await connection.execute(select(func.count()).select_from(manifest_chunks))
            ).scalar()
    versions = spec.libraries * spec.versions
    return CorpusSize(
        libraries=spec.libraries,
        versions=versions,
        articles=spec.articles,
        chunks_per_version=round((per_version or 0) / versions),
        chunk_rows=rows or 0,
    )
