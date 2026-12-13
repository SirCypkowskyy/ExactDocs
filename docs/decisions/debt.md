# Architecture debt

!!! abstract "TL;DR"
    - Run `just arch-debt --base "$(git merge-base origin/develop HEAD)"` before a PR.
    - The checked-in list must match the source exactly. Each entry can shrink or disappear.
    - A split can move a named finding once. Size and builder excess must shrink.

| | |
|---|---|
| **Status** | Accepted, 2026-12-13 |
| **Scope** | Python and web source under the [source architecture rules](../architecture/conventions.md#source-architecture-report) |
| **Decided by** | ExactDocs maintainers |
| **Issue** | #806 |

## Context

An allowance for an entire file would let another class or constant slip into it.
A project-wide count would let a fix in one domain pay for an unrelated violation in
another. Blocking every existing violation immediately would prevent incremental splits.

## Decision

Keep the measured findings in `packages/exactdocs/tests/architecture/debt.tsv`.
Each sorted row holds a repository path, rule, offending symbol and positive excess,
separated by tabs. Line numbers help locate a finding in the reports but can move freely.
Repeated occurrences add up. A 321-line file owes 21 lines. A builder with 17 inputs
owes two inputs. A misplaced constant owes one removal or move.

The physical limit stays **300 lines** including comments and blank lines, even for one
definition. Every LF counts once. Count a final unterminated line too. The two generated
web files have explicit size exemptions. Fan-in and fan-out remain review signals.

The first measurement comes from develop at `4e50bc17418787f6086e724800b1a7e63535002a`.
It has 1,962 Python and 370 web findings. If the event base predates the checker, CI
still requires an exact snapshot and skips only the growth comparison. This also covers
the first release onto a branch without the gate. An unreadable revision always fails.
Once the base contains the checker, a missing ledger fails too.

CI checks the tested merge tree against the PR event's base SHA. Pushes to develop and main
compare against the previous SHA, catching growth from overlapping changes after merge.
A manual run checks the selected commit. The required Python aggregate
depends on this single job. The comparison rejects new identities, increased excess and
stale allowances, even if a PR edits the ledger to match new violations.

## Paying down debt

1. Run `just arch-debt` for the offline snapshot check. Compare `reports/debt.tsv` with
   the checked-in ledger. Inspect both architecture JSON reports for source locations.
2. Commit the exact reductions and removals alongside the source change. A smaller file
   immediately loses the unused allowance. A compliant file has no row.
3. For a split, add the old path as a fifth field on the new row. For example, a 450-line
   `models.py` may leave 380 lines in a new `models/_legacy.py`. Retire the 150-line
   excess and declare 80 at the destination with `models.py` as its source. Use full paths.
4. Run the base comparison above. The destination must be new under the original module's
   package. The same rule and symbol must disappear at the source. Only one destination
   can claim that row. Size, builder inputs and builder origins must strictly decrease.
   Other rules can move the same qualified symbol with the same or fewer occurrences.
   For example, moving `Reader.load` cannot pay for `Writer.load`. Once merged, the original
   path can stay as provenance or be removed. It grants no further allowance.

## Consequences

Tests pin the generated files and numeric limits. The job also checks the limits before
reading the ledger. There is no command to reset the base.
Reviewers still judge whether a move keeps the same responsibility and preserves behavior.
