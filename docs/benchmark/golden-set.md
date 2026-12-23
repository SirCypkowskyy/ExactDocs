# Golden set

!!! abstract "TL;DR"
    - 501 questions with known answers about the docs of five open source projects, three pinned
      versions each, in six question kinds: 321 from #345 and 180 added after the split (#746).
    - `just golden-validate` checks that every section a case names exists as a chunk the importer
      produces.
    - It is split once into a tuning part and a held-out part (160 and 161 cases): settings are
      chosen on the first and results published from the second. The 180 added cases are all
      held out, so the held-out part has 313 answerable questions and can detect a gain of 5
      points when 10% of the cases change, not one of 3.
    - No person has reviewed the cases. An independent agent review of a 90-case sample found 23
      wrong in some way (none wrong at its core, mostly missing sections) and fixed them; a second
      one, of 75 of the added cases, found 11 and fixed them. The other 336 cases were not
      reviewed.

The golden set (#345) is 501 questions with known answers about the documentation of five open
source projects, three pinned versions each. Every case names:

- the version it asks about;
- the sections of that version's docs that answer it;
- a short reference answer;
- the facts a correct answer must contain.

The benchmarks import each version with the real importer and ask the questions in that
version's library.

It lives in
[`packages/exactdocs/evals/golden/`](https://github.com/SirCypkowskyy/ExactDocs/tree/develop/packages/exactdocs/evals/golden):

| File | Holds |
|---|---|
| `corpus.yaml` | the projects and versions, pinned |
| `cases/<project>.yaml` | each project's cases |
| `split.yaml` | the held-out cases ([below](#tuning-and-held-out-parts)) |
| `review.yaml`, `review-added.yaml` | the independent reviews' verdicts ([below](#the-independent-review)) |

!!! note "The projects' docs are not in this repository"
    `just golden-validate` and the benchmarks fetch each pinned commit (`git fetch --depth 1`,
    about 65 MB in all) into a cache outside it.

## The corpus

Each version is pinned to the commit its release tag points at. None of the projects ships a
separate licence for its documentation, so the repository's licence covers the docs tree;
`corpus.yaml` holds the full commits and what each project brings to the set (an MkDocs site, MDX
pages, one long README, a large API reference, framework variants of the same pages).

<!-- bench:golden -->
| Project | Versions (pinned commit) | Docs paths | Licence | Attribution |
|---|---|---|---|---|
| [Starlette](https://github.com/encode/starlette) | 0.27.0 (`0c4b68a`), 0.52.1 (`e5b8a5d`), 1.10.0 (`8aa828c`) | `docs/` | BSD-3-Clause | Copyright © 2018, Encode OSS Ltd. |
| [Pydantic](https://github.com/pydantic/pydantic) | v1.10.22 (`5e6e87f`), v2.5.3 (`9f58e78`), v2.14.3 (`ea492e0`) | `docs/` | MIT | Copyright (c) 2017 to present Pydantic Services Inc. and individual contributors. |
| [TanStack Query](https://github.com/TanStack/query) | v4.36.1 (`6532ed3`), v5.0.0 (`3be9b45`), v5.90.3 (`4d8da1e`) | `docs/` | MIT | Copyright (c) 2021-present Tanner Linsley |
| [Zod](https://github.com/colinhacks/zod) | v3.23.8 (`ca42965`), v4.0.17 (`cc63f95`), v4.6.7 (`b500a2e`) | `README.md`, `packages/docs/content/` | MIT | Copyright (c) 2025 Colin McDonnell |
| [Electron](https://github.com/electron/electron) | v30.0.0 (`c37c7fd`), v38.0.0 (`7943386`), v45.3.2 (`9ee9e77`) | `docs/` | MIT | Copyright (c) Electron contributors; Copyright (c) 2013-2020 GitHub Inc. |

| Kind | starlette | pydantic | tanstack-query | zod | electron | All | Example |
|---|---|---|---|---|---|---|---|
| `identifier-lookup` | 17 | 17 | 18 | 18 | 17 | 87 | starlette 0.52.1: What is the default max_age of SessionMiddleware? |
| `how-to` | 20 | 20 | 19 | 21 | 18 | 98 | pydantic v2.14.3: How do I add a check that runs after Pydantic has validated a field? |
| `conceptual` | 18 | 18 | 17 | 18 | 17 | 88 | tanstack-query v5.90.3: Why does my query refetch every time the window gets focus? |
| `version-change` | 18 | 19 | 18 | 17 | 19 | 91 | zod v4.0.17: What should I use instead of .strict() and .passthrough() on objects? |
| `cross-page` | 17 | 17 | 16 | 15 | 18 | 83 | electron v30.0.0: BrowserView is deprecated. What do I replace it with and how do I place the new view in a window? |
| `unanswerable` | 10 | 11 | 11 | 10 | 12 | 54 | starlette 0.27.0: How do I send a 103 Early Hints response? |
| all | 100 | 102 | 99 | 99 | 101 | 501 | |
<!-- /bench -->

## Question kinds

Each case has exactly one kind (`metadata.kind`):

- `identifier-lookup`: an API name, option or command;
- `how-to`: the steps to do something;
- `conceptual`: what something is or why it behaves as it does;
- `version-change`: what changed in or by this version;
- `cross-page`: the answer needs sections of at least two articles;
- `unanswerable`: this version's docs do not answer it, so the case names no section. A good
  answer says so instead of answering from another version or from memory.

The table above counts the cases per kind and project, with one example question per kind.

## How the cases were written and checked

Every case was written by an agent from the source at its pinned commit:

- the facts are taken from that version's text;
- each `unanswerable` case was searched for (`git grep`) in that version's whole docs tree;
- the same agent then checked each case against the source.

What a machine checks, on every case, with `just golden-validate`:

- the case loads as the dataset's models, has a unique name, one of the six kinds, the project of
  its file and a version the corpus pins;
- it has a reference answer, and sections and facts unless it is `unanswerable` (which has
  neither);
- every section it names exists at the pinned commit as a chunk the importer's own parser and
  chunker produce, so a case can only name a section ExactDocs can return.

!!! info "Where the checks run"
    CI checks the rules on every pull request. The section check needs the corpus cache, so it
    runs locally and wherever the cache is present. Details are in
    [What `golden-validate` checks](../evals/golden-set.md#what-golden-validate-checks).

## The independent review

No person has reviewed the cases. A second agent did (#490):

- its brief was to find what is wrong rather than to confirm it;
- it is not the agent or the prompt that wrote them;
- it reviewed a random sample: `just golden-review sample` drew three cases of each kind in each
  project, 90 in all, with a fixed seed, from the set as it was before any fix.

For each case it read the docs at the pinned commit and checked:

- that the expected sections state every fact, not merely imply it;
- that the reference answer is right for that version;
- that no other section of that version answers the question as well without being listed;
- the kind (a `cross-page` case is wrong when one article states every fact);
- for `unanswerable` cases, that no page of that version answers it, searching the whole docs tree
  for the question's words, synonyms and API names;
- for `version-change` cases, the neighbouring versions.

Each verdict is in
[`evals/golden/review.yaml`](https://github.com/SirCypkowskyy/ExactDocs/tree/develop/packages/exactdocs/evals/golden/review.yaml):
correct, fixed or removed, the problems, and a note quoting the source that proves each one.
`just golden-validate` checks the file against the cases. How the review works and what each
problem means: [Reviewing the golden set](../evals/golden-set.md#reviewing-the-golden-set).

<!-- bench:golden-review -->
- Sample: 90 cases, 3 per kind and project, seed 490, drawn from golden set `sha256:39f6f9d5e909d128`.
- Reviewed by: independent review agent (adversarial brief; not the agent that wrote the cases), 2026-11-23.
- Verdicts: 67 correct, 23 fixed, 0 removed.
- Wrong cases: 23 of 90, 25.6% (95% Wilson interval 17.7% to 35.4%).

| Problem | Cases |
|---|---|
| `unsupported-fact` | 3 |
| `missing-section` | 17 |
| `wrong-kind` | 6 |

| Kind | Wrong / reviewed |
|---|---|
| `identifier-lookup` | 3 / 15 |
| `how-to` | 3 / 15 |
| `conceptual` | 4 / 15 |
| `version-change` | 8 / 15 |
| `cross-page` | 5 / 15 |
| `unanswerable` | 0 / 15 |

| Project | Wrong / reviewed |
|---|---|
| electron | 3 / 18 |
| pydantic | 3 / 18 |
| starlette | 4 / 18 |
| tanstack-query | 9 / 18 |
| zod | 4 / 18 |
<!-- /bench -->

The sample is a stratified one with 10 to 12 cases per stratum, so the plain share of wrong cases
above is within half a point of the share weighted by stratum size (25.3%). What the review found
(three cases had two problems each):

- **No case was wrong at its core.** No reference answer was wrong for its version, every expected
  section answers its question, and all 15 `unanswerable` cases held: none is answered anywhere in
  its version's docs.
- **Missing sections, 17 cases.** Another section of the same version answers the question as
  well. Each section was added to its case. The kinds of section:
    - the API reference page next to the guide the case names (`useMutation`'s `scope`,
      `useQuery`'s `keepPreviousData`, `refetchOnWindowFocus`);
    - a tutorial that repeats the table of a guide;
    - the ESLint rule page that says not to put a query result in a dependency array;
    - a release note for a "since when" question;
    - a deprecation note in the breaking changes.
- **Wrong kind, 6 cases.** Five `cross-page` cases have every fact in one article (the second
  article adds nothing), and one `version-change` case asks about no change. They are now `how-to`
  and `conceptual`.
- **Unsupported facts, 3 cases.** A fact stated only in a neighbouring section (a codemod, the
  mutation variant of a util) or only implied (that `lifespan` replaces `on_startup`). The facts
  and reference answers were narrowed to what the sections state.
- **By kind**, `version-change` cases were wrong most often (8 of 15), then `cross-page`; by project,
  TanStack Query (9 of 18), whose guides and API reference pages often say the same thing.

!!! warning "Most cases are not reviewed"
    The 23 wrong cases of the sample are fixed; the other 231 cases were not reviewed. If the
    sample is representative, about 59 of them (41 to 82 at the interval's ends) have problems of
    the same kinds, mostly missing sections.

What this means for the results:

- The sections the review added answer the question as well as the one listed, so they are
  marked as **alternatives** of the part they answer (`alternative: true`, #501): 21 sections in
  the 17 cases. 4 of those cases still need two parts.
- recall@k and MRR count a hit on any section a case lists, and section recall and nDCG@10 count
  each part once. A configuration or tool that returns the other answering section (often an API
  reference page) is not scored a miss ([Method](method/metrics.md#retrieval-metrics)).
- Until #501, recall@k counted only the first listed section, and these sections counted for
  nDCG@10 and section recall as parts the answer also needed.

The golden set's fingerprint has changed since. The [ingestion run](ingestion/index.md) and the
[retrieval run](retrieval/index.md) were recorded again after each:

| Change | Fingerprint |
|---|---|
| before the review | `sha256:39f6f9d5e909d128` |
| the fixes | `sha256:7dd51c59057c279a` |
| marking the alternatives | `sha256:a00997851150e3b0` |
| one heading without its attribute list (#594) | `sha256:100484c7ccdb1b89` |
| 180 questions added for the held-out part (#954) | `sha256:b035b4f6c1fa60bc` |

Since #571 the chunker cuts a heading's attribute list (`{#config-both}`) out of its heading path,
so one Pydantic v2.5.3 case now names its section `[Config and model_config both defined]`. The
ingestion run and the text scorer's calibration were recorded again on it (#591), and the
retrieval run and the [Grounded Docs run](comparison/index.md) on 26 and 27 November (#598). On
`sha256:a00997851150e3b0` the results run on 25 November with #571's chunker missed that case;
on the new fingerprint BM25 finds it at rank 1 again, one answerable case (0.4 points) higher at
every k.

### Wording

`just golden-review checks` measures how the questions are worded against the docs of their
version (on 2026-11-23, after the fixes):

- Over the 267 answerable cases, the expected section holds on average 60.7% of a question's
  content words (weighted by how rare each word is in that version) and the best other section
  59.3%. The expected section is the best match on words for 58.8% of the questions.
- 6 questions (2%) share a run of five words or more with their section, two of them because they
  quote an error message.
- `identifier-lookup` and `version-change` questions lean towards their section (it is the best
  match for 69% and 64% of them), as they name the API or the change. `how-to` and `conceptual`
  questions are worded closer to other sections than to their own (by 0.6 and 3.0 points).
- No two questions of the same version are near-duplicates; 4 pairs ask the same thing of two
  versions, by design.

The questions were paraphrased, not copied from their sections, so their wording does not favour
keyword search (BM25) over embeddings.

## The cases added after the split

Every question of the first 321 was read by someone tuning the search: the failure reading of
#732 covers both parts. So #746 wrote 180 new answerable questions, which nobody tuned on or read
the failures of, and held them all out:

- One agent per project wrote 36 from that project's docs at the pinned commits: 7
  `identifier-lookup`, 8 `how-to`, 7 `conceptual`, 7 `version-change` and 7 `cross-page`
  questions, 12 per version. Zod v3.23.8 is one README, so its 7 `cross-page` questions are on
  the two v4 versions and v3.23.8 has one more of each other kind.
- The writers were not shown the failure reading, the variants or any result, and ran no search
  on their questions; they followed [Adding a case](../evals/golden-set.md#adding-a-case), and
  `just golden-validate` checks the new cases as it checks the others.
- Their words overlap their sections less than the first set's do: the expected section holds on
  average 51.9% of a question's content words and the best other section 52.3% (60.7% and 59.3%
  for the 267 older answerable cases), and it is the best match on words for 54.4% of them
  (58.8%). One question shares a run of five words with its section.
- They are listed in `split.yaml` under `added`, apart from the drawn split
  ([The split](../evals/golden-set.md#the-split)).

A sample of them was reviewed as #490 reviewed the first set: `just golden-review sample --added
--seed 746` drew three cases of each kind in each project (75 of the 180), and an agent per
project that did not write them checked each against the docs with the same brief. The verdicts
are in `evals/golden/review-added.yaml`:

<!-- bench:golden-review-added -->
- Sample: 75 cases, 3 per kind and project, seed 746, drawn from golden set `sha256:c310f0108c69ea3b`.
- Reviewed by: independent review agent (adversarial brief; not the agent that wrote the cases), 2026-12-16.
- Verdicts: 64 correct, 11 fixed, 0 removed.
- Wrong cases: 11 of 75, 14.7% (95% Wilson interval 8.4% to 24.4%).

| Problem | Cases |
|---|---|
| `unsupported-fact` | 1 |
| `wrong-reference` | 1 |
| `missing-section` | 6 |
| `wrong-section` | 4 |
| `ambiguous` | 1 |

| Kind | Wrong / reviewed |
|---|---|
| `identifier-lookup` | 3 / 15 |
| `how-to` | 2 / 15 |
| `conceptual` | 0 / 15 |
| `version-change` | 2 / 15 |
| `cross-page` | 4 / 15 |

| Project | Wrong / reviewed |
|---|---|
| electron | 3 / 15 |
| pydantic | 1 / 15 |
| starlette | 2 / 15 |
| tanstack-query | 3 / 15 |
| zod | 2 / 15 |
<!-- /bench -->

- **The defects are the same kinds, and fewer.** Missing sections (6) and sections that do not
  state the fact their part needs (4) again lead: a migration note or an SSR guide that repeats
  the reference page, an alternative that names the API but not the asked detail. One extra fact
  contradicted another page of the same version, one reference left out a default. Every one was
  fixed; no case was removed or renamed.
- The other 105 added cases were not reviewed. If the sample is representative, about 15 of them
  (9 to 26 at the interval's ends) have problems of the same kinds.

## Tuning and held-out parts

A variant whose settings were chosen on the questions it is scored on cannot be told from one that
fits them. So the set is split once (#732) into a **tuning** part, on which settings are chosen,
and a **held-out** part, from which results are published.

| | cases | answerable |
|---|---:|---:|
| tuning | 160 | 134 |
| held-out, drawn | 161 | 133 |
| held-out, added (#746) | 180 | 180 |
| held-out | 341 | 313 |

- The split is stratified: half of every project's questions of every kind is in each part. It
  was drawn with seed 732 and is recorded in `packages/exactdocs/evals/golden/split.yaml`
  ([how](../evals/golden-set.md#the-split)).
- The 180 questions of #746 were written after it and are all held out
  ([above](#the-cases-added-after-the-split)).
- `just retrieval-bench --part held-out` and `just retrieval-grid --part held-out` ask one part.

**What the held-out part can show.** McNemar's test finds a difference at the 5% level in four
runs of five (80% power) when it is at least (Connor's approximation):

| Cases that change between the two configurations | held-out part (313) | held-out part before #746 (133) | whole set (447) |
|---|---:|---:|---:|
| 5% | 3.5 points | 5.4 points | 3.0 points |
| 10% | 5.0 points | 7.6 points | 4.2 points |
| 15% | 6.1 points | 9.3 points | 5.1 points |
| 20% | 7.1 points | 10.8 points | 5.9 points |

About 5% to 10% of the cases change at recall@5 between two searches, and 15% to 20% at recall@1
with a reranker. So the held-out part now detects a gain of 5 points with 10% of the cases
changing; before #746 it confirmed one of about 8. It still cannot tell a gain of 3 from none
with 10% changing (that needs about 870). A smaller difference is reported with its interval and
called not significant. The results recorded before #746 are on the 133.

**Why one split, and what would do better.**

- *Cross-fitting* (settings chosen on four fifths, scored on the fifth, for each fifth) scores
  every case with settings not chosen on it and so tests on all 267. It needs a rule that picks
  the settings without a person, it tests the rule and not one setting, and it does nothing for
  what a person has read: the [failure reading](retrieval/failures.md) covers every case. It is
  not implemented.
- *More questions* is the only way to more power and to cases nobody has read. A gain of 5 points
  with 10% of the cases changing needs about 310 held-out answerable cases, which #746 reached;
  a gain of 3 points needs about 870. New cases go to the held-out part by listing them in
  `split.yaml` under `added`.

## Adding a case

1. Pick a project and version.
2. Read the page at the pinned commit.
3. Write the case in `cases/<project>.yaml`.
4. Run `just golden-validate --projects <project>`. A wrong heading path lists the closest
   sections the article has.

The step-by-step guide and the pitfalls this corpus shows (pages without H1, TanStack Query
framework pages, Zod's MDX, Pydantic's includes) are in [Adding a case](../evals/golden-set.md#adding-a-case).

!!! note
    Adding or changing a case changes the golden set's fingerprint, so the recorded runs and these
    pages are refreshed in the same pull request ([Method](method/runs.md#refreshing-these-pages)).
