# Paths that differ only in letter case

!!! abstract "TL;DR"
    - On a disk that folds letter case (APFS and NTFS by default), an import leaves out every
      file whose path clashes in case with another's, and lists each one as a problem of the job.
    - It does not import both: the import reads files from a checkout on disk, and that disk
      cannot hold both names.

| | |
|---|---|
| **Status** | Accepted, 2026-12-11 |
| **Scope** | `GitGateway.left_out`, `GitCli` (`_leave_out_twins`), `ImportVersionUseCase` |
| **Issue** | #773 |
| **Decided by** | Proposed in #773 (its option 1) |

## Context

An import checks the selected files out into a folder and reads them from there. A repository
may hold `docs/Guide.md` and `docs/guide.md`, or `Docs/a.md` and `docs/b.md`. On a disk that
folds case, git writes one file for the first pair, under either name and with either text, and
puts `b.md` in the folder `Docs`. Before #773 the import read that file and published it, so a
path could come back with another file's text, and the other file was gone without a word.
Linux and the Docker image check out to a case-sensitive disk and are not affected.

## Decision

After the checkout, `GitCli` asks whether the folder's disk folds case (whether `.git` opens as
`.GIT`), so the check follows the work root's disk and not the operating system. Only then
it lists the checked-out paths (`git ls-files -t -s`, capped at
`EXACTDOCS_MAX_TREE_LISTING_BYTES`) and removes each path that is not on disk under its own
name, or that shares one file with another path. `GitGateway.left_out(folder)` names them. The
import lists them among the selected files and skips each one as `unreadable`, with a reason that
says its path clashes in case with another's. A resumed import fetches again and gets the same
result.

## Considered options

- **Read the clashing files with `git cat-file`** (#773's option 2), so both are imported as on
  Linux. Rejected for now: every reader of the checkout (articles, reStructuredText includes,
  the README, `context7.json`, images) opens `folder / path`, and all of them would need a
  second source of bytes. The clash is rare and only happens off the Docker image.
- **Keep the file git wrote and report the other one.** Rejected: the file kept may hold the
  other file's text, which is the wrong answer the product exists to prevent.
- **Check on macOS only.** Rejected: case folding belongs to the disk. A case-insensitive
  volume on Linux or a WSL checkout under `/mnt/c` folds case too, and APFS can be formatted
  case-sensitive.

## Consequences

- On such a disk both twins are missing from the version, each named in the job's problems.
- HFS+ stores names decomposed (NFD), so a non-ASCII path git writes composed is not on disk
  under its own name: it is left out too, with the same reason. Before, it was imported under
  the disk's spelling of its path.
- A repository whose path list is longer than `EXACTDOCS_MAX_TREE_LISTING_BYTES` fails to
  import on such a disk, with the error that names the setting.
