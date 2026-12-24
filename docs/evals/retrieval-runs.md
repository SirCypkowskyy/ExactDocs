# Retrieval benchmark runs

!!! abstract "TL;DR"
    - `retrieval.json` records everything needed to recompute a result: the corpus commits, the
      environment, the models and settings, and every case's outcome.
    - The recorded run (22 December 2026, one Apple M1 Pro, ExactDocs `0dbdc1d`, the 501 cases of
      #954) covers BM25 and the local models on a subset of the matrix. No hosted configuration has
      run yet.
    - BM25 scores recall@5 94.2% at `default` and `h6`, 94.0% at `h2` and 93.1% at `merge-400`. No
      chunking differs significantly from `default`, which comes first and stays the default.
    - Hybrid on bge-small reaches 96.2% at `merge-400`, 2.0 points over BM25 at `default`: now
      significant (p 0.031), but under the 5-point margin, so BM25 stays the default for the local
      budget too.
    - The MiniLM cross-encoder no longer helps BM25, and it makes hybrid search worse.
    - The machine was shared with other work, so this run's latencies are not a speed measurement.
      Speeds come from [the run of November](#speed-the-run-of-november).
    - The manual *Eval* workflow runs BM25 at `default` with `--check`. The local and hosted parts
      never run in CI.

## Reproducing a result

`retrieval.json` (`schema_version` 1, read by #349) records, besides the metrics:

| Field | What it holds |
|---|---|
| `golden`, `cases`, `projects` | the golden set's fingerprint, its cases and projects |
| `corpus` | every pinned version as `project`, `version`, `commit` |
| `environment` | the ExactDocs commit (`-dirty` with uncommitted changes), Python, platform, CPU count, and the versions of `exactdocs`, `fastembed`, `onnxruntime`, `pydantic-ai-slim` and `pydantic-evals` |
| `chunkings` | each chunking configuration's name and library settings |
| `results` | one entry per result ([below](#per-result)) |
| `recommendations` | per `budget`: the `configuration`, `chunking`, `usd_per_1000_questions`, the `reasons` and the recall@5 `test` against the cheaper default |
| `statistics` | how the intervals and tests were computed: `seed`, `resamples`, `confidence`, `alpha` and the methods |

### Per result

??? info "Fields of each entry in `results`"
    - `configuration`, `chunking`, `budget`, `mode`, `rerank`, `status` and `reason`;
    - `models`: each role's `<profile>:<model>`, the profile's `kind` and `base_url`, and for a
      local model the Hub `revision` it was pulled at and its `dimensions`;
    - `settings`: the `ai` settings it ran with (the roles, `rerank_with`, the reranker's `top_n`
      and timeout, the judge's timeout, HyDE and agentic limits; never a key);
    - `metrics`, `by_kind`, `by_project`, each with its `intervals`;
    - `index`, `fallbacks`, `reranked`, `rerank_fallbacks`, `misses`, `errors`,
      `wrong_version_cases`, `left_version_cases`;
    - `rows`: every case's outcome by case name (its kind, project, rank, nDCG, section ranks,
      wrong version, empty, search time, tokens and USD, and since #575 `context_tokens`,
      `tokens_to_hit` and, scored from text, `cut_hits`; since #1101 `fallback_reason`, why a
      search was not reranked or was answered by a cheaper mode), from which the metrics,
      intervals and tests can be recomputed;
    - `rows_from`: set when the rows come from a later run than the metrics;
    - `recorded_by`: set when a later run replaced the whole result (#575): that run's ExactDocs
      commit, platform, CPU count and date;
    - `versus_default`: the paired tests against its budget's default, or against the model-free
      default when no result of the budget ran without a reranker fallback (#1101).

The recorded run is `packages/exactdocs/evals/results/retrieval.json` and `retrieval.md`.
`schema_version` changes when a field is renamed or removed. #489 only added fields, so it is
still 1, and a report without them still reads.

## The recorded run

| Run | |
|---|---|
| Recorded | 22 December 2026, for #1055 |
| Golden set | the 501 cases of #954, 447 answerable (`sha256:b035b4f6c1fa60bc`) |
| Machine | one Apple M1 Pro (10 CPUs), macOS, local models on the CPU |
| ExactDocs | `0dbdc1d` (develop) |
| Time | 3 h 8 min, two processes side by side at `nice 5` |

It ran the same subset of the matrix as the run before it:

- `bm25` and `hybrid:bge-small-en-v1.5` at every chunking configuration;
- `bm25+ce` at `default`, `h6` and `h2`;
- `hybrid:bge-small-en-v1.5+ce` at `default` and `h6`;
- `hybrid:snowflake-arctic-embed-s` at `h6` (the second local embedding model);
- `hybrid:bge-base-en-v1.5` did not run, nor did any hosted configuration, which needs a
  real-providers run.

Five commands ran it, one chunking each (`h6` in two):

```bash
just retrieval-bench --offline --chunkings default --configs 'bm25,bm25+ce,hybrid:bge-small-en-v1.5,hybrid:bge-small-en-v1.5+ce' --out <dir>
just retrieval-bench --offline --chunkings h6 --configs 'bm25,bm25+ce,hybrid:snowflake-arctic-embed-s' --out <dir>
just retrieval-bench --offline --chunkings h6 --configs 'hybrid:bge-small-en-v1.5,hybrid:bge-small-en-v1.5+ce' --out <dir>
just retrieval-bench --offline --chunkings h2 --configs 'bm25,bm25+ce,hybrid:bge-small-en-v1.5' --out <dir>
just retrieval-bench --offline --chunkings merge-400 --configs 'bm25,hybrid:bge-small-en-v1.5' --out <dir>
```

The five reports were merged into one: their results in chunking order, then the recommendations
and the tests against each budget's default made again from all of them with the benchmark's own
`recommend` and `against_defaults`. Every result keeps its per-case `rows`, so every one has
intervals, a paired test against its budget's default (#489) and recall within each token budget
(#575). No question failed, no search fell back to another mode or skipped its reranker, and no
result was of another version.

!!! warning "The latencies of this run say nothing about speed"
    Test suites and builds used the same machine during the run. The `p50 ms`, `p95 ms` and
    `index s` columns, and the p95 in the recommendations' reasons, hold what was measured under
    that load. Use the figures [below](#speed-the-run-of-november) instead.

### What it found

recall@5 of every configuration, and what a paired test on the same 447 questions says against
BM25 at `default` (McNemar, mid-p). The November run had 267 answerable questions, so the first
two columns are not paired.

| Configuration | 26 and 27 November | 22 December | against BM25 at `default` |
|---|---|---|---|
| BM25 at `default` | 91.4% | 94.2% | - |
| BM25 at `h6` | 90.3% | 94.2% | +0.0, p 1 |
| BM25 at `h2` | 92.9% | 94.0% | -0.2, p 0.82 |
| BM25 at `merge-400` | 91.8% | 93.1% | -1.1, p 0.15 |
| hybrid on bge-small at `default` | 93.3% | 95.3% | +1.1, p 0.29 |
| hybrid on bge-small at `h6` | 94.0% | 95.5% | +1.3, p 0.17 |
| hybrid on bge-small at `h2` | 90.6% | 94.4% | +0.2, p 0.86 |
| hybrid on bge-small at `merge-400` | 94.0% | 96.2% | **+2.0**, p 0.031 |
| hybrid on arctic-embed-s at `h6` | 86.5% | 94.2% | +0.0, p 1 |
| BM25 with the cross-encoder at `default` | 93.6% | 92.6% | -1.6, p 0.20 |
| BM25 with the cross-encoder at `h6` | 93.3% | 92.8% | -1.3, p 0.26 |
| BM25 with the cross-encoder at `h2` | 89.5% | 89.7% | **-4.5**, p 0.0025 |
| hybrid on bge-small with the cross-encoder at `default` | 92.9% | 92.6% | -1.6, p 0.24 |
| hybrid on bge-small with the cross-encoder at `h6` | 93.3% | 92.8% | -1.3, p 0.31 |

- **The shipped BM25 got better.** On the 267 questions both runs asked, BM25 at `default` rose
  from 91.4% to 94.4% recall@5 (p 0.035) and from 70.8% to 76.0% recall@1 (p 0.017). That is
  #800, which made the index rank identifier parts and match prefixes. On the 133 of these
  questions that the [variants run](../benchmark/retrieval/variants.md) of December also asked,
  the search before #800 gives every one the rank it had in November. The shipped search gives
  312 of the 313 held-out questions the rank they have here.
- **The new questions are not what moved the results.** BM25 at `default` scores 94.4% on the 267
  old questions and 93.9% on the 180 of #954.
- **Hybrid on bge-small puts the answer first more often than BM25** at every chunking, by 4.5 to
  5.6 points against BM25 at `default` (p 0.038 or under). At `merge-400` it also has more answers
  in the first five. That is one of ten local results tested, and no correction was made for it.
- **The cross-encoder lost its lead.** It gives almost the same order as in November (93.6% and
  92.9% recall@5 at `default` on the 267 old questions, one gained and three lost), while BM25
  rose past it. Its effect on BM25 is the same on the old questions (-1.5 points) and the new ones
  (-1.7), neither significant.

What the cross-encoder does to the search it reranks, at the same chunking:

| Reranked search | recall@1 | recall@5 | nDCG@10 |
|---|---|---|---|
| BM25 at `default` | +1.6, p 0.48 | -1.6, p 0.20 | -0.004, p 0.72 |
| BM25 at `h6` | +2.5, p 0.25 | -1.3, p 0.25 | +0.005, p 0.69 |
| BM25 at `h2` | **-4.9**, p 0.033 | **-4.2**, p 0.006 | **-0.053**, p < 0.001 |
| hybrid on bge-small at `default` | **-4.5**, p 0.026 | **-2.7**, p 0.019 | **-0.040**, p < 0.001 |
| hybrid on bge-small at `h6` | -3.8, p 0.050 | **-2.7**, p 0.019 | **-0.034**, p < 0.001 |

- **arctic-embed-s caught up.** On the 267 old questions it went from 86.5% to 94.4% recall@5
  (p < 0.001), level with BM25. Since #782 hybrid search fuses by score and puts the model's
  instruction in front of a query, and its BM25 half is the better one of #800.

## Speed: the run of November

The run of 26 and 27 November 2026 (#598, ExactDocs `7f532c0`, five self-hosted runner VMs, Linux
aarch64, 2 vCPUs each) is still the one to quote for speed. Its
other numbers are on [Every run](../benchmark/retrieval/history.md).

| Search | p95 per question |
|---|---|
| BM25 | 120 ms at `default`<br/>183 ms at `h6`<br/>62 ms at `h2`<br/>97 ms at `merge-400` |
| hybrid on bge-small | 246 ms at `default`<br/>301 ms at `h6`<br/>182 ms at `h2`<br/>222 ms at `merge-400` |
| with the cross-encoder | about 15 s (32 candidates) |

| Step | Time |
|---|---|
| embedding the corpus, bge-small | 2 h 27 min at `default`<br/>3 h at `h6`<br/>1 h 21 min at `h2`<br/>2 h 11 min at `merge-400` |
| embedding the corpus, arctic-embed-s | 3 h 8 min |
| BM25 | about a minute per chunking, import included |

On a 4-CPU runner, on 24 November, embedding at `default` took 25 minutes with bge-small (about
50 with bge-base) and the cross-encoder 2.5 s per question. #800 has since made BM25 match prefixes, which costs a few milliseconds a
search ([the decision](../decisions/lexical-search.md#consequences)); these figures are from
before it.

## Running it with local models

```bash
EXACTDOCS_MODELS_DIR=~/.cache/exactdocs/models uv run exactdocs models pull \
  BAAI/bge-small-en-v1.5 Xenova/ms-marco-MiniLM-L-6-v2 \
  snowflake/snowflake-arctic-embed-s BAAI/bge-base-en-v1.5
EXACTDOCS_MODELS_DIR=~/.cache/exactdocs/models just retrieval-bench --offline
```

- The pull is the only step that needs the network.
- The models then run on the CPU (ONNX Runtime, half the cores per call).
- Embedding the corpus dominates the run time (`index` seconds per model and chunking in the
  report), then the cross-encoder; see [Speed](#speed-the-run-of-november).

## Running the hosted part

!!! warning "Only by hand, never in CI"
    The hosted part calls real providers, so only a person starts it.

The manual *Retrieval eval (real providers)* workflow (`.github/workflows/eval-providers.yml`)
with the input `benchmark` ticked runs the job *Retrieval benchmark with real providers*. It:

- configures profile `eval` from the same repository variables as the suite:
  `EVAL_PROVIDER_KIND`, `EVAL_PROVIDER_BASE_URL`, `EVAL_PROVIDER_API_VERSION`,
  `EVAL_EMBEDDING_MODEL`, `EVAL_LLM_MODEL`, `EVAL_JUDGE_MODEL`, and the secret
  `EVAL_PROVIDER_API_KEY`;
- pulls the local models;
- runs `--allow-providers` on `benchmark_configs` (default `bm25,*+judge,*:hosted*`) with
  `benchmark_args` (e.g. `--chunkings default`).

The report is the artifact `retrieval-bench-providers`. Locally the same is one command with the
roles in the environment:

```bash
EXACTDOCS_AI__PROVIDERS__EVAL__KIND=openai EXACTDOCS_AI__PROVIDERS__EVAL__API_KEY=... \
EXACTDOCS_AI__EMBEDDING__MODEL=eval:text-embedding-3-small EXACTDOCS_AI__LLM__MODEL=eval:gpt-4.1-mini \
just retrieval-bench --allow-providers --configs 'bm25,*+judge,*:hosted*'
```

The tests run the hosted part on stand-ins only (`tests/evals/test_retrieval_bench.py`, marked
`eval`, and `retrieval_bench.feature`):

- the term-hash embedding;
- one `FunctionModel` that rates as the judge, writes for HyDE and browses as the agent, priced.

They check the plumbing, the wrong-version rate of 0 and that cost reaches the report. Their
numbers are never results.

## When it runs

- **By hand, before a release that touches retrieval or chunking**: the manual *Eval* workflow
  (`eval.yml`) runs BM25 at the `default` chunking through the benchmark (step *Retrieval
  benchmark*, about a minute) with `--check`. It fails on a wrong
  version, an error, or recall@5 or nDCG@10 more than 2 points below the recorded run (the same
  golden set and projects are required).
- **Never in CI**: the local and hosted parts. Refresh the recorded run by hand when ranking,
  chunking or a model changes.
- **Pull request CI** runs the quick tests only.
