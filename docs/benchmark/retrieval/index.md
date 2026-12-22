# Retrieval results

!!! abstract "TL;DR"
    - Recorded on 22 December 2026 on the whole golden set (447 answerable questions), with no
      provider, every result grouped by article as `search_docs` returns it (#575).
    - BM25 scores alike at every chunking: 94.2% recall@5 at `default` and `h6`, 94.0% at `h2`,
      93.1% at `merge-400`. `default` comes first and is the shipped default.
    - Hybrid on bge-small at `default` puts the answer first more often than BM25 (82.1% against
      76.5%, p 0.002). In the top 5 it leads significantly only at `merge-400` (96.2%, +2.0 points,
      p 0.031), under the 5-point margin a default needs.
    - The MiniLM cross-encoder no longer improves BM25 at `default` or `h6` (no metric differs
      significantly). It lowers recall@5 at `h2` and on hybrid search.
    - Within the first 1,000 tokens BM25 at `default` holds the answer in 43.6% of the cases, at
      `h6` in 46.8% (p 0.014).
    - No configuration returned a result of another version, and none signalled "no answer" on any
      of the 54 unanswerable cases.

Every retrieval configuration that could run, at every chunking configuration, on the whole
[golden set](../golden-set.md). The metrics are defined in [Method](../method/metrics.md#retrieval-metrics);
the default each budget gets is on [Recommended defaults](../defaults.md).

## Which page do I need

| Page | What it holds |
|---|---|
| [Why the first result is wrong](failures.md) | the 78 questions BM25 at `default` did not answer first in the run of November, each with its cause (#732) |
| [Rerankers, the query and result size](variants.md) | rerankers, query and index variants, fusion and how little a search can return, on the held-out part (#732, #734, #735); the fusion and query instruction confirmed in the app (#745) |
| [Every result](results.md) | every configuration at every chunking, against the budget's default, within a token budget, per kind, project and model |
| [Rank 1 at no more context](rank-one.md) | the grid's variants for rank 1 (#575): what they found |
| [Rank 1: every table](rank-one-tables.md) | the grid's tables behind it |
| [Grouped by article](grouping.md) | the grid run of the grouping as shipped, and what it changed |
| [Windows and baselines](grid-variants.md) | the grid's keyword grep baseline, fixed token windows and `h6` hybrid cells (#494) |
| [Every run](history.md) | every recorded run of the benchmark and the grid, sortable and filterable |

## The recorded run

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval.json` |
| Recorded | 22 December 2026, for #1055 |
| Golden set | the 501 cases of #954, 447 answerable (`sha256:b035b4f6c1fa60bc`) |
| Machine | one Apple M1 Pro (10 CPUs), macOS, with no provider |
| Duration | 3 h 8 min, two processes side by side ([the commands](../../evals/retrieval-runs.md#the-recorded-run)) |

A full local matrix would take far longer, so it ran a subset:

- `bm25` and `hybrid:bge-small-en-v1.5` at every chunking;
- `bm25+ce` at `default`, `h6` and `h2`, and `hybrid:bge-small-en-v1.5+ce` at `default` and `h6`;
- `hybrid:snowflake-arctic-embed-s` at `h6`;
- `hybrid:bge-base-en-v1.5` did not run here; its run at `default` is in [Windows and baselines](grid-variants.md).

Every result keeps each case's outcome, so every one has intervals, a paired test against its
budget's default and recall within a token budget
([Intervals and significance](../method/metrics.md#intervals-and-significance)).

!!! warning "Not a speed measurement"
    The machine ran test suites and builds at the same time, so the latencies and index seconds of
    this run cannot be compared with any other. The figures to quote are those of
    [the run of November](../../evals/retrieval-runs.md#speed-the-run-of-november): a p95 of 120 ms
    for BM25 at `default` and 222 ms for hybrid at `merge-400`, and about 15 s per question with
    the cross-encoder, on 2 vCPUs.

!!! note "What changed since the run it replaces"
    The run it replaces is that of 26 and 27 November, on 321 cases
    ([old against new for every configuration](../../evals/retrieval-runs.md#what-it-found)).

    - The golden set has 180 more questions (#954).
    - BM25 ranks identifier parts and matches prefixes (#800). On the 267 answerable questions
      both runs asked, this took BM25 at `default` from 91.4% to 94.4% recall@5 (p 0.035) and from
      70.8% to 76.0% recall@1 (p 0.017).
    - Hybrid search fuses by score and puts the model's instruction in front of the query (#782).
    - The cross-encoder orders the old questions almost as it did, so the better BM25 has caught up
      with it.

!!! note "No hosted configuration is in the recorded run"
    That is hybrid on a hosted embedding model, HyDE, agentic search and every configuration
    reranked by the LLM judge. They run only from the manual *Retrieval eval (real providers)*
    workflow (`.github/workflows/eval-providers.yml`) with the `benchmark` input ticked, or
    locally with `--allow-providers`
    ([Running the hosted part](../../evals/retrieval-runs.md#running-the-hosted-part)). None of them is in the recorded
    run. Hosted rerankers over BM25 at `default`, Jina's `jina-reranker-v3` and an LLM judge
    (`claude-haiku-5.5`), were measured apart from it on the held-out part: both reach 97.7%
    recall@5 against BM25's 93.2% (+4.5, p 0.016)
    ([Rerankers, the query and result size](variants.md#rerankers-735),
    [Recommended defaults](../defaults.md#hosted-models)). Hosted embedding models, HyDE and
    agentic search are not measured at all.

<!-- bench:retrieval-run -->
- Golden set: 501 cases, fingerprint `sha256:b035b4f6c1fa60bc`, projects starlette, pydantic, tanstack-query, zod, electron.
- ExactDocs commit `0dbdc1de3e1f057cf703f18bd0288c6d6313ee2e` (`0.1.1.post582.dev0+0dbdc1de`), Python 3.14.8, Darwin arm64, 10 CPUs.
- Libraries: fastembed 0.9.1, onnxruntime 1.32.0, pydantic-ai-slim 2.80.0, pydantic-evals 2.80.0.

| Project | Version | Commit |
|---|---|---|
| starlette | 0.27.0 | `0c4b68ac4e179a788e38bac28f299dcad0f36e99` |
| starlette | 0.52.1 | `e5b8a5d200504a2608bed11fe6f66b1d20b9ae2c` |
| starlette | 1.10.0 | `8aa828ceaff764a2e57932fb42fdf105a47c4c83` |
| pydantic | v1.10.22 | `5e6e87f7da283d8d13965d0186c88acdd531eda9` |
| pydantic | v2.5.3 | `9f58e785a5f1f2c34437f6e9b6adcd5b969e0df4` |
| pydantic | v2.14.3 | `ea492e04654ab7f7a1f9287ea912419452ead4dd` |
| tanstack-query | v4.36.1 | `6532ed3cbe49f04b3cb31f80ea88b5886416d51a` |
| tanstack-query | v5.0.0 | `3be9b4580ef8face761e354e5dc57bb56c9ff4a1` |
| tanstack-query | v5.90.3 | `4d8da1e29e97ad5b0c151822d4962849515b4478` |
| zod | v3.23.8 | `ca42965df46b2f7e2747db29c40a26bcb32a51d5` |
| zod | v4.0.17 | `cc63f950158db212c5e9b75e7d22faca851ea624` |
| zod | v4.6.7 | `b500a2ee95134f81d74da7911d7378dd2853d042` |
| electron | v30.0.0 | `c37c7fd3c48d686e4b98431aaf1a1187f603e758` |
| electron | v38.0.0 | `79433861fe10e4f7841153461fd3778b400a4c0b` |
| electron | v45.3.2 | `9ee9e7718172287d068cee397097c2d79a137eec` |
<!-- /bench -->

## What it shows

- **BM25 scores alike at every chunking**: 94.2% recall@5 at `default` and `h6`, 94.0% at `h2` and
  93.1% at `merge-400`. No difference in recall@5, recall@1, MRR or nDCG@10 is significant.
    - `default` comes first by the benchmark's ordering and is the shipped default (#381).
    - In November `h6` had a significantly lower MRR and nDCG@10 than `default`. It no longer does
      (p 0.26 and 0.25).
    - `h2` returns about twice the text: 7,478 estimated tokens in a question's ten results
      against 3,562.
- **At the same amount of context `default` is far ahead of `h2`, and a little behind `h6`** (#575).
    - Within the first 1,000 estimated tokens of what BM25 returned, a section that answers is
      there in 43.6% of the cases at `default` and 29.3% at `h2`; within 2,000, 72.3% against
      52.8% (both significant).
    - `h6`, whose chunks are shorter, holds it more often: 46.8%, 76.7% and 93.7% within 1,000,
      2,000 and 4,000 tokens, against 43.6%, 72.3% and 90.8% (p 0.014 or under).
    - `merge-400` holds it less often within 1,000 tokens (39.8%, p 0.006).
- **Hybrid search on bge-small** reaches 95.3% recall@5 and 82.1% recall@1 at `default`, and
  96.2% recall@5 at `merge-400`, the best of the run.
    - At every chunking it puts the answer first more often than BM25 at `default` (+4.5 to +5.6
      points, p 0.002 to 0.038), with a significantly better MRR and nDCG@10.
    - In the top 5 only `merge-400` is significantly ahead (+2.0 points, p 0.031). `default`, `h6`
      and `h2` are not (+0.2 to +1.3, p 0.17 to 0.86).
    - At `default` and `h6` it also holds the answer within 1,000, 2,000 and 4,000 tokens more
      often than BM25 at `default` (all significant).
- **The cross-encoder** (MiniLM over 32 candidates) does not improve the search it reranks.
    - Over BM25 at `default` and `h6` nothing changes significantly: recall@1 +1.6 and +2.5 points
      (p 0.48 and 0.25), recall@5 -1.6 and -1.3 (p 0.20 and 0.25).
    - At `h2`, whose chunks are longer than its window, it loses 4.9 points of recall@1 (p 0.033)
      and 4.2 of recall@5 (p 0.006) against BM25 there.
    - On hybrid search it loses 2.7 points of recall@5 at `default` and at `h6` (p 0.019 both),
      and 4.5 of recall@1 at `default` (p 0.026).
    - In November it put the answer first more often than BM25 at `default` (p 0.04). BM25 has
      improved since, and the cross-encoder's order has not
      ([What it found](../../evals/retrieval-runs.md#what-it-found)).
- **snowflake-arctic-embed-s** at `h6` is level with BM25 at `default` (94.2% recall@5, p 1). In
  November it was significantly below.
- **The intervals per kind and per project** are about twice as wide as the whole set's (around
  ±10 points of recall@5 on some 50 cases): differences of a few points there say little.
- No configuration returned a result of another version, and none signalled "no answer" on any of
  the 54 unanswerable cases: `search_docs` gives a caller no way to tell an unanswerable question
  from an answerable one by its results today.
- On `cross-page` questions, section recall@5 is 27 points below recall@5 for BM25 and 21 for
  hybrid at `default`: a hit on one page of the answer is common, all of its pages much rarer.
