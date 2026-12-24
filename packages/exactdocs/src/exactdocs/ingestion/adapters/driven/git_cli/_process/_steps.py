"""``GitSteps``: run git isolated, under a time limit, an output cap and the folder watchdog."""

import asyncio
import os
import tempfile
from asyncio.subprocess import DEVNULL, PIPE, Process
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._answers import proxy_trouble
from exactdocs.ingestion.adapters.driven.git_cli._disk import measure
from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.adapters.driven.git_cli._process._credentials import offer
from exactdocs.ingestion.adapters.driven.git_cli._process._environment import git_environment
from exactdocs.ingestion.adapters.driven.git_cli._process._output import Output
from exactdocs.ingestion.adapters.driven.git_cli._process._pipes import kill_group, read, settle
from exactdocs.ingestion.adapters.driven.git_cli._too_big import OutputTooBigError
from exactdocs.ingestion.constants._git import (
    _MAX_STEP_OUTPUT,
    _RUN_PREFIX,
    _TOO_BIG,
    FETCH_TIMEOUT_SECONDS,
    MAX_FETCH_BYTES,
    MAX_FETCH_FILES,
    MAX_FETCHES,
    MAX_PROCESSES,
    MAX_TREE_LISTING_BYTES,
    TIMEOUT_SECONDS,
    WATCH_SECONDS,
)
from exactdocs.ingestion.errors import RepositoryTooLargeError, RepositoryUnreachableError
from exactdocs_kernel import OutboundNetwork, resolve_outbound


@dataclass(frozen=True, slots=True, kw_only=True)
class GitSteps:
    """Runs git processes; the fields hold the settings and slots every call shares."""

    git: str
    """Path of the ``git`` binary."""
    timeout: float = TIMEOUT_SECONDS
    """Seconds one call that is not a fetch may take."""
    max_tree_listing_bytes: int = MAX_TREE_LISTING_BYTES
    """The most bytes a preview's tree listing (``ls-tree -r``) may print; it is held in memory."""
    work_root: Path | None = None
    """Where fetches get their folders; the temp dir when None."""
    known_hosts: Path | None = None
    """Remembered SSH host keys; none are kept when None."""
    fetch_timeout: float = FETCH_TIMEOUT_SECONDS
    """For a whole fetch, not per git call."""
    max_fetch_bytes: int = MAX_FETCH_BYTES
    """Of the fetched repository plus its work tree."""
    max_fetch_files: int = MAX_FETCH_FILES
    """The most files a fetch folder may hold."""
    watch_interval: float = WATCH_SECONDS
    """Seconds between two measurements of a fetch folder."""
    fetch_slots: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(MAX_FETCHES), compare=False, repr=False
    )
    """Fetches wait here, so long imports cannot take every slot of ``slots`` from the checks."""
    slots: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(MAX_PROCESSES), compare=False, repr=False
    )
    """Bounds the cost of an unauthenticated endpoint: each slot is one git process, its helpers
    and up to ``max_output`` bytes of output (``max_tree_listing_bytes`` for a preview's listing,
    which also holds one of the ``preview_slots``).
    """
    network: OutboundNetwork = field(
        default_factory=lambda: resolve_outbound(os.environ), compare=False
    )
    """The proxy, ``NO_PROXY`` and CA bundle git is given (#538): bootstrap passes the instance's;
    by default the standard variables of this process."""

    def _stepper(
        self, folder: Path, url: str, deadline: float, auth: Auth | None
    ) -> Callable[..., Awaitable[Output]]:
        """Return ``git(*args)``: one isolated step inside ``folder`` under the call's deadline.

        A step may pass ``watch_bytes`` to hold ``folder`` to fewer bytes than
        ``max_fetch_bytes`` while it runs.

        Args:
            folder: The repository folder every step runs in.
            url: The repository URL; a ``file:`` one is trusted whoever owns it.
            deadline: Loop time by which every step must have finished.
            auth: The credential to offer, if any.

        Returns:
            The step function.
        """
        local = url.lower().startswith("file:")

        async def git(
            *args: str, cap: int = _MAX_STEP_OUTPUT, watch_bytes: int | None = None
        ) -> Output:
            """Run one git step in ``folder``.

            Every step may authenticate: checkout fetches the blobs it needs lazily.

            Args:
                *args: git's arguments.
                cap: The most bytes it may print.
                watch_bytes: The most bytes ``folder`` may hold meanwhile; ``max_fetch_bytes``
                    when None.

            Returns:
                What git printed, and its exit code.
            """
            return await self._run(
                ["-C", str(folder), *args],
                cap=cap,
                deadline=deadline,
                trust_local=local,
                watch=folder,
                watch_bytes=watch_bytes,
                auth=auth,
            )

        return git

    async def _run(
        self,
        args: Sequence[str],
        *,
        cap: int,
        limit: float | None = None,
        deadline: float | None = None,
        trust_local: bool = False,
        watch: Path | None = None,
        watch_bytes: int | None = None,
        auth: Auth | None = None,
    ) -> Output:
        """Run ``git <args>`` isolated (see the module docstring); the shared base for fetches.

        ``trust_local`` lets git read local repositories owned by another user. ``deadline`` (a
        loop time) replaces ``limit`` and is read once the slot is held. ``watch`` is a folder
        whose size is limited (to ``watch_bytes``, else ``max_fetch_bytes``) while git runs
        (``RepositoryTooLargeError``). ``auth`` is made
        available to this one process, in its private directory, and gone when it ends.

        Args:
            args: git's arguments (``-c credential.helper=`` comes first).
            cap: The most bytes it may print on stdout.
            limit: Seconds it may take; ``timeout`` when None.
            deadline: Loop time by which it must have finished; replaces ``limit``.
            trust_local: Let git read local repositories owned by another user.
            watch: A folder whose size is limited while git runs.
            watch_bytes: The most bytes ``watch`` may hold; ``max_fetch_bytes`` when None.
            auth: The credential to offer, if any.

        Returns:
            What git printed, and its exit code.

        Raises:
            RepositoryUnreachableError: The deadline had passed before git could start. Running
                out of time or printing more than ``cap`` bytes raises it too.
        """
        async with self.slots:
            seconds = self.timeout if limit is None else limit
            if deadline is not None:
                seconds = deadline - asyncio.get_running_loop().time()
                if seconds <= 0:
                    reason = "it took too long"
                    raise RepositoryUnreachableError(reason)
            if self.work_root is not None:  # not the system temp dir: it may be mounted noexec
                await asyncio.to_thread(self.work_root.mkdir, parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=_RUN_PREFIX, dir=self.work_root) as home:
                return await self._execute(
                    args,
                    cap=cap,
                    limit=seconds,
                    home=home,
                    trust_local=trust_local,
                    watch=watch,
                    watch_bytes=watch_bytes,
                    auth=auth,
                )

    async def _execute(
        self,
        args: Sequence[str],
        *,
        cap: int,
        limit: float,
        home: str,
        trust_local: bool,
        watch: Path | None = None,
        watch_bytes: int | None = None,
        auth: Auth | None = None,
    ) -> Output:
        """Start git in ``home``, read its output under the time limit, then kill its group.

        Args:
            args: git's arguments.
            cap: The most bytes it may print on stdout.
            limit: Seconds it may take.
            home: The call's private directory: git's home and working directory.
            trust_local: Let git read local repositories owned by another user.
            watch: A folder whose size is limited while git runs.
            watch_bytes: The most bytes ``watch`` may hold; ``max_fetch_bytes`` when None.
            auth: The credential to offer, if any.

        Returns:
            What git printed, and its exit code.

        Raises:
            RepositoryUnreachableError: git did not finish within ``limit``, or failed on the
                way through the proxy (the message names the proxy and the host).
            RepositoryTooLargeError: The watchdog found too many bytes or files in ``watch``.
            OutputTooBigError: git printed more than ``cap`` bytes.
        """
        max_bytes = self.max_fetch_bytes if watch_bytes is None else watch_bytes
        environment = git_environment(home, self.known_hosts, self.network)
        if auth is not None:
            await asyncio.to_thread(offer, environment, home, auth, self.known_hosts)
        if trust_local:
            config = Path(home, "gitconfig")
            await asyncio.to_thread(config.write_text, "[safe]\n\tdirectory = *\n", "utf-8")
            environment["GIT_CONFIG_GLOBAL"] = str(config)
        process = await asyncio.create_subprocess_exec(
            self.git, "-c", "credential.helper=", *args,
            stdin=DEVNULL, stdout=PIPE, stderr=PIPE, cwd=home, env=environment,
            start_new_session=True,
        )  # fmt: skip
        guard = asyncio.create_task(self._guard(process, watch, max_bytes)) if watch else None
        tripped: bool | None = False
        try:
            async with asyncio.timeout(limit):
                out, err = await asyncio.gather(
                    read(process, process.stdout, cap), read(process, process.stderr, None)
                )
                code = await process.wait()
        except TimeoutError:
            reason = f"no answer within {limit:g} seconds"
            raise RepositoryUnreachableError(reason) from None
        finally:
            # Also when git itself is gone: a helper (git-remote-https, ssh) may still hold the
            # pipes. The group id stays valid while any member lives.
            tripped = guard is not None and guard.done() and not guard.cancelled()
            by_files = tripped and guard is not None and guard.result()
            if guard:
                guard.cancel()
            kill_group(process)
            await settle(process)
        if tripped:
            if by_files:
                raise RepositoryTooLargeError(self.max_fetch_files, files=True)
            raise RepositoryTooLargeError(max_bytes)
        if len(out) > cap:
            raise OutputTooBigError(_TOO_BIG)
        stderr = err.decode(errors="replace").lower()
        if code != 0 and (reason := proxy_trouble(stderr, self.network)) is not None:
            raise RepositoryUnreachableError(reason)
        return Output(stdout=out, stderr=stderr, code=code)

    async def _guard(self, process: Process, folder: Path, max_bytes: int) -> bool:
        """Return (after killing git) as soon as ``folder`` holds too many bytes or files.

        Args:
            process: The git process.
            folder: The folder to measure.
            max_bytes: The most bytes it may hold.

        Returns:
            Whether the file limit was hit; otherwise the byte limit was.
        """
        while True:
            await asyncio.sleep(self.watch_interval)
            size, count = await asyncio.to_thread(measure, folder)
            if count > self.max_fetch_files or size > max_bytes:
                kill_group(process)
                return count > self.max_fetch_files
