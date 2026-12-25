"""Driven adapter for the git ports (remote, gateway, renames): the system ``git``, run defensively.

The URL comes from a user, so git is treated as a process that must not surprise us:

- the URL goes after ``--`` (and one starting with ``-`` is refused), so it is never an option;
- ``GIT_ALLOW_PROTOCOL`` limits transports to file/http/https/ssh: ``ext::`` and ``fd::``
  (which run commands) and ``git://`` are refused by git itself;
- the environment is built from scratch: no user or system git config, no ssh keys or agent
  (ssh is told to use no authentication at all), no askpass, no terminal prompt, a throw-away
  working directory;
- the process has no stdin, its own session, a timeout and capped output; its whole process
  group is killed whenever the call ends, so no helper outlives it, and its pipes are read to
  EOF before the call returns, so no file descriptor outlives it either;
- at most ``MAX_PROCESSES`` git processes run at once;
- git's stderr is only classified, never passed on: it may contain the URL.

Network: git talks to the repository's host and nothing else, with two things to know. It
follows an HTTP redirect on the first request (``http.followRedirects`` is git's default,
``initial``), so a configured server may send it to another host; a token is never sent there
(see below). And it honours ``http_proxy``/``https_proxy``/``all_proxy`` from the environment
(``_PASSTHROUGH``), so behind a proxy its traffic goes to that proxy.

Credentials (``credential=``) never travel in the URL or the argument list. A token reaches git
through ``GIT_ASKPASS``, a small script in the call's private temporary directory that answers
only prompts for the repository's own ``host[:port]`` (git asks again for any other host a
redirect leads to, and the script then refuses, so the redirect fails and the token is not
sent). A deploy key is written to a 0600 file in the same directory and named in
``GIT_SSH_COMMAND``; the directory, and with it the key, is deleted when the call ends. ssh
checks host keys against ``known_hosts`` (``accept-new``: unknown hosts are remembered, a
changed key is a hard ``HostKeyChangedError``) and never against a system file.

``fetch`` (the ``GitGateway`` port) builds on the same ``_run``. Into a folder of its own it
fetches one commit by SHA, ``--depth 1`` and ``--filter=blob:none`` (a server without filters just
sends more), and checks out only the sparse patterns made from the selection plus the root
README and ``context7.json``, so only those blobs are downloaded. The repository config is
written by us and sets no hooks, no submodules, no symlinks (they become small text files, so a
link can never point out of the folder), no fsmonitor, no auto-gc. A server that refuses a bare
SHA is asked for the caller's ref names instead, and the result must still be the pinned commit.

Content stays verbatim: ``.git/info/attributes`` (which beats the repository's own
``.gitattributes``) switches off text/eol conversion, filters, ``$Id$`` expansion and
``working-tree-encoding``, and no system attributes are read. File modes and symlink targets are
lost on purpose. On a disk that folds letter case (APFS, NTFS by default), two paths of the
commit that differ only in case cannot both be checked out: git writes one file under one of the
names, with either file's text. Every such path is removed from the folder and named by
``left_out``, so a file is never read under another file's name (#773).

While git runs, a watchdog measures the folder about once a second and kills the
process group when it holds too many bytes or files, so a hostile server cannot fill the disk.
The fetch deadline starts once the fetch has a slot (at most ``MAX_FETCHES`` at a time, apart
from the slots checks use). One data directory has exactly one job runner.
"""

from exactdocs.ingestion.adapters.driven.git_cli._adapter import GitCli
from exactdocs.ingestion.adapters.driven.git_cli._disk import sweep_stale_fetches
from exactdocs.ingestion.adapters.driven.git_cli._missing import MissingGit
from exactdocs.ingestion.adapters.driven.git_cli._too_big import OutputTooBigError

__all__ = ["GitCli", "MissingGit", "OutputTooBigError", "sweep_stale_fetches"]

_OutputTooBigError = OutputTooBigError  # ruff: ignore[non-empty-init-module]
"""A git step printed more than its cap: the path stored job steps know the error by."""
