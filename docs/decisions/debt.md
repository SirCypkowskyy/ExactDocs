# Architecture debt

!!! abstract "TL;DR"
    - Run `just arch-debt --base "$(git merge-base origin/develop HEAD)"` before a PR.
    - The checked-in list must match the source exactly. Each entry can shrink or disappear.
    - A split can carry one smaller residual per finding into a new module.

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

The initial measurement at `f0bf852e68cbe24c142a863dc160320008ca2b78` contains 1,962
Python and 370 web findings. Its release merge on main has the same source. Only those
two pre-gate commits use the pinned Git blob of this inventory. All other bases must
contain a ledger. A missing commit, blob or ledger fails the comparison.

CI checks the tested merge tree against the PR event's base SHA. Pushes compare against
the previous SHA. A manual run checks the selected commit. The required Python aggregate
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
   can claim that row, and its excess must strictly decrease. Once merged, the original
   path can stay as provenance or be removed. It grants no further allowance.

## Consequences

A one-off violation cannot transfer. Fix it as part of the split. A change to a checker or
threshold needs review of the affected diagnostics. There is no command to reset the base.
Reviewers still judge whether a move keeps the same responsibility and preserves behavior.
