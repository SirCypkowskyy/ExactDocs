# Comparing application contracts on pull requests

!!! abstract "TL;DR"
    CI compares the merge base with the proposed head. A deliberate contract change needs
    a reason and the exact set of differences in the pull request.

| | |
|---|---|
| **Status** | Proposed in #818 |
| **Scope** | Pull requests to ExactDocs |
| **Issue** | Refs #805 |

## Context

A move can change a generated schema name while leaving the committed OpenAPI file and its
generator in agreement. Ranking scores can stay the same when a section loses text. A manual
comparison leaves those regressions invisible to reviewers when an author forgets to run it.

## Decision

Run the [offline comparison](../architecture/conventions.md#comparing-a-move) in the required
Python check. Both revisions use the same workload and installed dependencies in separate
processes. Only committed sources count. Probe import failures always fail the check.

For an intentional difference the author commits a new declaration with a reason, changed field
paths and a digest over the full comparison, including the values. Reviewers see the scope
and rationale in the diff. The declaration must change in this PR. An old declaration cannot
approve a future change, and an additional difference invalidates the digest.

## Consequences

The lint job needs Git history and starts two local applications. Parallel runs share only
the fixture repository. A move must keep the probe imports working on both revisions or adapt
the probe to a common interface. This workload covers offline search and fallback behavior.
The stored job and startup tests still run separately, even for an intentional API change.
