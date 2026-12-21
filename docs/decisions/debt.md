# Architecture debt

!!! abstract "TL;DR"
    - Run `just arch-debt --base "$(git merge-base origin/develop HEAD)"` before a PR.
    - The checked-in list must match the source exactly. Each entry can shrink or disappear.
    - A split can move a named finding once. Size and builder excess must shrink.
    - Each domain, bootstrap, the kernel and the web client keep their own file.

| | |
|---|---|
| **Status** | Accepted, 2026-12-13 |
| **Scope** | Python and web source under the [source architecture rules](../architecture/conventions.md#source-architecture-report) |
| **Decided by** | ExactDocs maintainers |
| **Issue** | #806, #859, #869, #870, #871, #872, #892, #893, #916, #924, #932, #950, #956, #961, #980 |

## Context

An allowance for an entire file would let another class or constant slip into it.
A project-wide count would let a fix in one domain pay for an unrelated violation in
another. Blocking every existing violation immediately would prevent incremental splits.

## Decision

Keep the measured findings in `packages/exactdocs/tests/architecture/debt/`, one file per
owner: `bootstrap.tsv`, `catalog.tsv`, `identity.tsv`, `ingestion.tsv`, `retrieval.tsv`,
`usage.tsv`, `kernel.tsv` and `web.tsv`. Each sorted row holds a repository path, rule,
offending symbol and positive excess, separated by tabs. Line numbers help locate a finding in the reports but can move freely.
Repeated occurrences add up. A 321-line file owes 21 lines. A builder with 17 inputs
owes two inputs. A misplaced constant owes one removal or move.

The physical limit stays **300 lines** including comments and blank lines, even for one
definition. Every LF counts once. Count a final unterminated line too. The two generated
web files have explicit size exemptions. Fan-in and fan-out remain review signals.

The first measurement comes from develop at `f7a7ced4cb2faef2e082cb0bee00052af803ac4f`.
It has 1,961 Python and 370 web findings. If the event base predates the checker, CI
still requires an exact snapshot and skips only the growth comparison. This also covers
the first release onto a branch without the gate. An unreadable revision always fails.
Once the base contains the checker, a missing ledger fails too.

CI checks the tested merge tree against the PR event's base SHA. Pushes to develop and main
compare against the previous SHA, catching growth from overlapping changes after merge.
A manual run checks the selected commit. The required Python aggregate
depends on this single job. The comparison rejects new identities, increased excess and
stale allowances, even if a PR edits the ledger to match new violations.

## Adding a rule

A rule added after the ratchet starts with findings nobody has fixed yet. Its first rows go
into `packages/exactdocs/tests/architecture/adopted/<rule>.tsv`, in the ledger's format: the
builder result check (#869) found 47 positional results in 32 builders, and the package layout
rules (#893) found 8 crowded directories, 8 sibling families and 7 module names. The origin
count started following helpers and local classes in #870, which put 6 builders over the limit
of 15. No builder was over it before, so the wider count is adopted like a new rule. The exposure
rules (#871) found 183 public functions with one importer and 5 second export paths. The closed
value set rule (#916) found 68 documented strings. A base
without a rule's file predates the rule. CI then compares that rule's rows with the file as if the base
had recorded it. A listed row can shrink or disappear. A row outside the list, or one above its
listed count, fails. CI still prints the additions and checks every other row. Once the base
contains the file, the ordinary ratchet applies, even if the last finding has disappeared or
the module that implements the rule was renamed.

A rule the web analyzer takes on after Python enforced it gets its own list,
`adopted/web/<rule>.tsv` (`WEB_ADOPTABLE_RULES`), with only `web/` rows: the base ledger then
counts as enforcing the rule for the web only once it records a web row of it. The web
`package-width` rule (#911) found 9 directories over the limit this way.

Until main contains a rule, a test keeps every row of it in the ledger within its list, so a
paydown on develop cannot block the release. When a split moves a listed `builder-tuple`,
`builder-origins`, `module-name`, `single-importer` or `duplicate-export` row, keep its fifth
field until that release. When a module is renamed, move its rows in the list to the new path;
the check reads the base's list at the renamed paths, so that is no added row. After that
release, delete the list and its rule's name in `ADOPTABLE_RULES` in one change; the test then
has nothing to check for that rule. A list deleted before that release leaves the release
nothing to bound the rule's rows by, so it fails with new debt (see "A checker that finds
more").

The `builder-tuple` list went that way after v0.15.0 brought it to main (#892), and the
`builder-origins` list with #980 (see "A checker that finds more"): `adopted/` no longer has
them, and `ADOPTABLE_RULES` no longer names their rules, so their rows follow the ordinary
ratchet. The other lists in `adopted/` are on main since the same release and can go the same
way, each in its own change.

Until main has a list, the list certifies itself in a pull request straight into main, such as
a hotfix. The check against main reads the list from the change, because main has none to
read, so such a change can add a row to the ledger and to the list together and pass. Pull
requests into develop are checked against develop, which has the list, and cannot. The release
then brings the larger list to main as if it had been reviewed. A reviewer of a pull request
into main reads every added or raised row in `adopted/` as new debt.

Only the rules named in `ADOPTABLE_RULES` can have a list, and only while the base ledger has
no row of that rule. A list for any other rule fails the check, so it cannot admit new debt
under a rule the base already enforces.

A list stays what was reviewed. Once the base has it, CI still reads it on every change. A
row added to it or raised fails, because the release to a base without the file would take
the larger list as reviewed. Deleting the file while its rule is still named in
`ADOPTABLE_RULES` fails too. Bringing a deleted list back therefore needs the name added
again in `archcheck/constants/_debt.py`, where a reviewer sees it. The one exception is a row
that a changed checker finds in the base tree, below.

`package-width` and `module-family` rows sit on `<dir>/__init__.py` and cannot be transferred.
Splitting a crowded directory shrinks its row in place. The new subpackage gets no allowance:
it must hold at most 9 modules and no family from its first commit.

## A checker that finds more

A fix to the checker can find debt the base tree already had. #932 is the case: a function
in a private module whose only importer read it through the package `__init__.py` was not
reported. A module split into a package behind a re-exporting `__init__` lost its
`single-importer` findings that way: 19 of them in identity, retrieval and ingestion.
Without a rule for this, the fixed checker would report them as new debt.

When a change edits the checker, the check runs two checkers on the base tree: the base's
own and the change's. Both run on one extract of the base commit: every `packages/*/src` and
`packages/*/tests` directory and its `web/scripts/constants.json`. The base's checker finds
its stored step type lists where its own settings put them, and the change's checker reads
the same base copies. Nothing comes from the change's working tree except the change's
checker. What the change's checker finds beyond the base's own checker is base debt. Each
such row counts on top of the base ledger, follows renames like any other base row, and may
also be added or raised in a list in `adopted/` that the base already has. The ledger and the
list are admitted from that one set. The job prints these rows before the comparison and
adds them to the job summary, because nobody opens the log of a green job.

The change's checker is `archcheck/` and `report_modules.py`, and that is a rule for changes
to it: they may import only modules under `archcheck/`, besides the standard library and
installed packages. A helper added beside `report_modules.py` is not copied onto the base
tree, so the run fails there. Put it under `archcheck/`. Any edit in those two places runs
both checkers, `archcheck/debt.py` included.

Nothing else is admitted. A finding that both checkers report is not base debt, even when
the base ledger lacks it. That happens on develop when two changes that each passed merge
without being checked together, and it stays new debt until someone pays it. A comment
edited under `archcheck/` admits nothing, since both checkers then report the same. A
finding that is new in the change, or larger than in the base tree, still fails. If either
checker cannot measure the base tree, the check fails and names the base commit and the
checker.

That last case covers a change that moves the stored step type lists and points the checker
at their new place: the change's checker finds no lists in the base tree. Such a move takes
two changes. The first adds the lists under their new names and leaves the old ones. The
second switches the checker and deletes the old ones, and its base then has both.

Closing a blind spot admits whatever entered through it, however recently, and the admitted
rows look like any reviewed row afterwards. The printed list in the job is the review. In
#932, 17 of the 19 rows had been reviewed in `adopted/single-importer.tsv` at their old
paths. The other two sat behind a layer's facade before that rule was adopted (#845 and
#914 merged before #915).

A rule that has no list in the base's `adopted/` and none of whose findings the base's own
checker reports admits nothing this way (#975). A base whose checker predates a rule finds
none of that rule's findings, so against main the change's checker would otherwise admit
every finding of the rule in main's tree. The rule's list in the change is then the
reviewed bound, for the rows main has and the rows it lacks. Against main the two checkers
therefore only add rows of rules main already has, by a list or by a finding of its own
checker, such as a later fix to `misplaced-constant`, which develop admitted and which main
would otherwise refuse as new debt at the release. Develop keeps its lists, so on develop a
checker fix admits rows of every rule that has one.

The bound is read from the base, not from the change, so deleting a list too early cannot
leave the release open. If develop deletes a list and its name in `ADOPTABLE_RULES` before
main has the rule, develop's own check allows it, but the release then has no list for the
rule and admits none of its findings in main's tree: every row of the rule is new debt, and
the release fails until the list and the rule's name are back. A rule renamed in the
checker, or a fix that finds the first rows of a rule the base's checker reports none of, is
the same case as a new rule, on develop too: its rows go into a list under `ADOPTABLE_RULES`
(see "Adding a rule").

So the PR that fixes the checker records the findings it brings back in the ledger, and in
the rule's list while main lacks the rule. #932 added 19 rows to both. It also dropped the
31 list rows still under `retrieval/models.py`, a module split up before; six of them belong
to functions whose rows it added again at the modules that now hold them.

#980 is the same case for `builder-origins`, a rule main already has: counting the record
fields a builder reads added 14 rows and raised 3, recorded in the ledger. The same change
deleted `adopted/builder-origins.tsv` and the rule's name in `ADOPTABLE_RULES`. The list could
not hold one of the raised rows: `build_ingestion` keeps `bootstrap/_wire/ingestion.py` in its
fifth field since that module was split, so the test bounds it by the list row at the old
path, while the check admits what the changed checker finds at the row's current path only.
Main has had the rule since v0.15.0, so the list bounded nothing the ordinary ratchet does not.

Such a fix measures main's tree too when develop is released, and what develop added since
the last release is not base debt there. Before #980, `AiServices.build` was at 12 origins on
develop and the record fields it reads were not counted. Measured with them, it was at 16 in
main's tree (v0.15.0) and 23 in develop's: the 7 between were new debt against main, although
each change that brought them passed its own check. A checker fix that finds more in code
develop changed since the last release therefore blocks the next release, unless it is merged
right after a release or the builders it reports come back to main's numbers first. #980 was
merged after v0.16.0 for that reason. Run the check against main
(`check_debt.py --base origin/main`) before merging one.

## One file per owner

Two PRs in different domains used to edit the same flat file, and a stale merge could lose
a reduction or bring a finding back. Since #859 the source path decides the file.
`DEBT_OWNERS` in `archcheck/constants/_debt.py` maps each name to its source prefix. A path under
`packages/exactdocs/src/exactdocs/<name>/` goes to `<name>.tsv`, which covers the five domains
and bootstrap. The kernel package goes to `kernel.tsv` and `web/` to `web.tsv`. No file owns
the three modules at the package root, so they cannot carry debt.

The check reads all eight files as one inventory and compares that union with the base. It
fails on a missing file, any other file in the directory, a row in the wrong file, a key
recorded twice and a leftover flat `debt.tsv`. An empty owner keeps an empty file. A transfer
stays inside one file: its destination must sit below the source module or the package of
the module that source replaced, and a move into another owner's file is refused. A module
that Git reports as renamed into another owner's directory takes its rows to that owner's
file, where they are held at the same numbers.

The split moved 2,244 rows owing 102,689 and changed none. Since main has the shards (v0.14.1),
the base is read from its shards too: a flat `debt.tsv` is refused at head and at the base
(#865).
On a passing comparison the job prints every changed row once, `-` for the base row and `+`
for the current one, then both totals.

## Docstrings

The same job compares docstrings with the merge base (#872,
[what it reads](../architecture/conventions.md#source-architecture-report)). A removed
docstring fails the job. It has no row in the ledger and no list in `adopted/`: the finding
exists only in the change that makes it, so there is nothing to carry forward and no
allowance to shrink. Put the text back, or delete the definition with it. A shortened
docstring, and one whose definition is gone, is printed before the ledger is checked and does
not fail. On GitHub both show as warnings on the file and in the job summary.

## Paying down debt

1. Run `just arch-debt` for the offline snapshot check. Compare `reports/debt/` with
   the checked-in files. Inspect both architecture JSON reports for source locations.
2. Commit the exact reductions and removals alongside the source change. A smaller file
   immediately loses the unused allowance. A compliant file has no row.
3. For a split, add the old path as a fifth field on the new row. For example, a 450-line
   `models.py` may leave 380 lines in a new `models/_legacy.py`. Retire the 150-line
   excess and declare 80 at the destination with `models.py` as its source. Use full paths.
4. Run the base comparison above. The destination must be new under the original module's
   package. The same rule and symbol must disappear at the source. Only one destination
   can claim that row. Size, builder inputs and builder origins must strictly decrease.
   Other rules can move the same qualified symbol with the same or fewer occurrences.
   For example, moving `Reader.load` cannot pay for `Writer.load`. Keep the original path
   in the fifth field until main has the row at its new path: the release check against main
   still finds the row there. The field grants no further allowance.

   The check enforces this (#956). A row that keeps its key needs no field against develop,
   and a field added back to an existing row is refused there, so a dropped field could not be
   repaired before the release. When a change drops the fifth field of a row that stays, the
   check reads the ledger of `origin/main`. If main lacks the row at its current path and
   still holds the row the field names, at that path or on a leftover of it, the change fails
   and names the field to keep. Once main has the row at its new path, the field can go. Main
   is read at its own paths, so a row whose module was renamed whole since main keeps its
   field until the release too. A clone without `origin/main` skips this, and so does the
   check against main itself, which is the release check. CI fetches every branch.

   A split that turns `models.py` into a package leaves modules directly in `models/`, such
   as `models/_unsplit.py`, whose rows name `models.py` (#950). Such a module is a leftover
   while `models.py` is gone from the base tree. A row on a leftover moves to any new path
   under `models/`, such as `models/_reader.py`, when the new row names `models.py` as its
   fifth field. The check looks for the source at `models.py` first. When the base has no row
   there, it takes the row with the same rule and symbol on the leftover that names
   `models.py`. If two leftovers hold one, the move is refused as ambiguous. The other
   conditions still apply: the destination is new and in the source's owner file, the row
   disappears at the source, one destination claims it and the excess does not grow.

   To turn `models.py` into a package by renaming it, give every row of the renamed module
   `models.py` as its fifth field in the same change, and make its size row at least one line
   smaller: a move must shrink a size excess, and builder inputs and origins the same way.
   Its rows then find their source like rows of any other split, and the release check
   against main finds them through the field. A
   module renamed without the field (identity's models in #944) keeps its rows where they
   are: a row in the base cannot gain a fifth field later, so its rows cannot reach the rest
   of `models/`. They shrink in place, follow a whole rename, move under the module's own
   package, or go when the module is deleted (#960 did that). #961 tried to let such rows move
   and was dropped: without the field nothing tells a leftover's rows from any other row in
   the directory, so every row there could have moved anywhere under it.

   Keep `models.py` in the fifth field on every later move. The same row then finds its
   source against develop, where it sits on a leftover, and against main, which may still
   have it on `models.py`. A row can move again between releases: from `models/_reader.py`
   to `models/_writer.py`, still naming `models.py`. Naming the leftover itself
   (`models/_unsplit.py`) keeps the older range: only paths under `models/_unsplit/`.
   A row moved into a subpackage, such as `models/_reader/core.py`, is no longer on a
   leftover. It cannot move again until the next release, and after that only under
   `models/_reader/core/`. Make that a row's last move, or move it to a module directly in
   `models/` first.

   Nothing else gets this range. A module deeper in the package
   (`models/_index/_fusion.py`) is not a leftover, so its rows move only under its own
   package. A fifth field whose module still exists, or whose package does not hold the
   source row, opens nothing either. That covers a module moved whole, which keeps its old
   field, and an origin that Git reports as renamed.
5. For a moved or renamed module, record its rows at the new path with no fifth field. The
   check asks Git which files were renamed (`git diff --name-status -M`) and reads the base
   ledger at the new paths, so a moved finding is held like one that stayed: it cannot grow.
   Git pairs a deleted file with one added file by content. A file Git does not pair with
   the old one gets no allowance, whatever its row says.

   Changes that already passed this check are judged one at a time: the first-parent
   commits of `origin/develop` after the base, up to the last of them that the checked tree
   contains. Their answers are chained, so a module moved in one pull request and cut by
   more than half in a later one is still the same module when a release compares develop
   with main. Everything after that point is one diff. The commits of the branch under
   test are never chained, because nobody checked them one by one: a move in one commit and
   a rewrite in the next would otherwise carry an allowance to unrelated code. Neither are
   the commits of a side branch that a true merge brought into develop (#924): a branch
   forked from one of them has its merge base with develop there, off develop's first-parent
   line, and none of them was checked on its own. Inside one
   pull request a moved module therefore has to keep at least half of its content. Stage
   the move (`git mv`) before a local run, because the last diff reads the index. A refused
   "new debt" for a finding that a deleted base file also had says so.

   Two cases stay out of the rename map. A `package-width` or `module-family` row stays on
   its directory, because Git pairs `__init__.py` files on a shared docstring and the row
   counts the directory's other files. And when the new path lies inside the old module's
   package (`models.py` to `models/_legacy.py`), the ledger decides. If some row names
   `models.py` in its fifth field, the change is the split of step 3 and the fifth-field
   rules apply to every row. If no row does, the whole module moved into its own package
   and its rows are held like those of any renamed module. A leftover is a split only when
   a new row of the change takes one of its rows through `models.py` and Git pairs it with
   a path deeper in its directory, for example when `models/_unsplit.py` is deleted and
   `models/_reader/core.py` keeps most of it. Its rows then stay on the leftover for the
   new rows to claim. Paired with a module beside it, such as `models/_core.py` in a plain
   rename, a leftover is followed like any renamed module, and the new module is a
   leftover too. Keep `models.py` in the fifth field of its rows: while another row names
   `models.py`, the release to main reads the pair of `models.py` with the new module as a
   split, and only that field finds the rows main still has there.

## Consequences

Tests pin the generated files and numeric limits. The job also checks the limits before
reading the ledger. There is no command to reset the base.
Reviewers still judge whether a move keeps the same responsibility and preserves behavior.
