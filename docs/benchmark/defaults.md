# Recommended defaults

!!! abstract "TL;DR"
    - **No models:** BM25 at chunking `default`, the shipped default: 94.2% recall@5, the best of
      the model-free results. No other chunking differs significantly.
    - **Local models:** keep BM25 at `default`. The best local result, hybrid on
      `bge-small-en-v1.5` at `merge-400`, reaches 96.2%: 2.0 points more, significant (p 0.031) but
      under the 5-point margin. It puts the answer first more often (81.7% against 76.5%, p 0.008),
      so hybrid search is worth turning on where embedding the docs is acceptable.
    - **Local reranker:** where an operator turns reranking on, configure
      `gte-reranker-modernbert-base` on a GPU (through TEI) or a CPU with many cores. On a small
      CPU leave reranking off: MiniLM, recommended there until now, no longer improves BM25 and
      makes hybrid search worse. Reranking stays off by default: the recall@5 gain of
      `gte-reranker-modernbert-base` (+3.2 on 313 questions, p < 0.001) is under the 5-point
      margin (#744).
    - **Hosted reranker:** where an operator turns reranking on with a hosted model, Jina's
      `jina-reranker-v3` and an LLM judge both reach 97.7% recall@5 (+4.5, p 0.016), under the
      5-point margin, so reranking stays off by default (#735). Hosted embedding models, HyDE and
      agentic search are not measured yet; for them the local recommendation applies.
    - **Decision model:** not recommended. The open `nimble` ranks as well as
      `gte-reranker-modernbert-base` and takes about 30 times longer on the same GPU (#1101).
      TypeSafe's Jev is not measured.
    - **Result size:** with a reranker a search returns 3 results (`query-docs`: 1,000 tokens),
      about 970 tokens and 28% of ten BM25 chunks, with no quality metric worse. Without one,
      `query-docs` returns 3,000 tokens (about 2,400) and `search_docs` 5 results (#734).
    - From the retrieval run recorded on 22 December 2026 (#1055), every result grouped by article
      as `search_docs` returns it (#575). Reranker and result-size numbers come from
      [their own run](retrieval/variants.md) of December, on the held-out part.

The configuration ExactDocs recommends for each budget, from the recorded
[retrieval run](retrieval/index.md) on the [golden set](golden-set.md).

!!! note "When a dearer budget gets its own default"
    Only when it beats the cheaper one by at least 5 points of recall@5 **and** the difference is
    significant on the same cases (McNemar's test, p under 5%;
    [How a default is chosen](method/index.md#how-a-default-is-chosen)).

<!-- bench:defaults -->
| budget | configuration | chunking | USD / 1000 questions | why |
|---|---|---|---|---|
| none | `bm25` | `default` | $0.0000 | best none configuration: `bm25` at `default`: recall@5 94.2%, nDCG@10 0.810, MRR 0.841, wrong-version rate 0, p95 197 ms, $0.0000 per 1000 questions |
| local | `bm25` | `default` | $0.0000 | best local configuration: `hybrid:bge-small-en-v1.5` at `merge-400`: recall@5 96.2%, nDCG@10 0.845, MRR 0.881, wrong-version rate 0, p95 408 ms, $0.0000 per 1000 questions; +2.0 points of recall@5 over `bm25`, under the 5-point margin (McNemar mid-p 0.0309): the cheaper `bm25` at `default` stays the default |
| hosted | not measured yet: needs a real-providers run | - | - | - |
<!-- /bench -->

The p95 in the table was measured on a machine that did other work, so it says nothing about
speed. The latencies below are from
[the run of November](../evals/retrieval-runs.md#speed-the-run-of-november), on 2 vCPUs.

## No models

Use **BM25 at chunking `default`**, the shipped default.

It comes first in the table above with 94.2% recall@5. The other chunkings do not differ from it
significantly in recall@k, MRR or nDCG@10
([Retrieval results](retrieval/results.md#against-the-budgets-default)):

- `h6` (every heading starts a chunk) has the same recall@5 (p 1). Its chunks are shorter, so the
  answer is within the first 1,000 estimated tokens of what it returns in 46.8% of the cases
  against 43.6%, and within 2,000 in 76.7% against 72.3% (both significant). It answers slower:
  p95 183 ms against 120 ms on 2 vCPUs in November.
- `h2` (only `#` and `##` start a chunk) reaches 94.0% (p 0.82) and returns about twice the text
  per question: 7,478 estimated tokens in ten results against 3,562. The answer is within the
  first 1,000 tokens in 29.3% of the cases, within 2,000 in 52.8% (both significantly fewer).
- `merge-400` reaches 93.1% (p 0.15).

What `default` is:

- Library settings `split_level` 3 and `max_chars` 4,000: headings `#` to `###` start a chunk,
  and a chunk over 4,000 characters is cut again at deeper headings.
- It replaced `h6` as the shipped default
  ([#381](https://github.com/SirCypkowskyy/ExactDocs/issues/381)), on the numbers of the
  time.[^381-numbers] Until November its MRR and nDCG@10 were significantly better than those of
  `h6`; with the BM25 of #800 they no longer are. Moving back would need a significant gain of 5
  points, and `h6` gains none. **A library added without chunking settings gets this chunking.**

!!! tip "Libraries that already exist keep their chunking"
    A library stores its chunking, so the change re-chunks none of the libraries that exist.
    Those added with ExactDocs 0.4 or earlier keep `h6` (`split_level` 6, no bound). To move one,
    set its chunking to `split_level` 3 and `max_chars` 4,000 in the library's settings; its
    versions are re-chunked from the stored text.

[^381-numbers]: Those numbers counted only a case's first section and undercounted `h2` and
    `merge-400`.

## Local models

Keep **BM25 at `default`**.

- **Hybrid search on `BAAI/bge-small-en-v1.5`**, the best local configuration, reaches 96.2%
  recall@5 at `merge-400`, 95.5% at `h6` and 95.3% at `default`.
    - At `merge-400` that is 2.0 points more than BM25 at `default`: significant on the same cases
      (McNemar mid-p 0.031), and under the 5-point margin. At `default` and `h6` the gain in
      recall@5 is not significant (p 0.29 and 0.17).
    - It ranks the answer higher at every chunking. At `default`, recall@1 is 82.1% against 76.5%
      (p 0.002), with MRR and nDCG@10 significantly better too.
    - It needs the corpus embedded first. In November that took 2 h 11 min for the whole golden
      corpus at `merge-400` on a 2-vCPU VM and 25 minutes at `default` on a 4-CPU runner, and a
      search had a p95 of 222 ms on the VM.
- **Checked on 29 November (#656, #684)**, on the golden set and the BM25 of the time (91.4%
  recall@5 and 70.8% recall@1 at `default`), on an Apple M1 Pro's CPU
  ([The local default decided](retrieval/local-default.md)):
    - ExactDocs' hybrid search on bge-small at `h6` reaches 94.0% recall@5 (+2.6, p 0.12) and
      76.0% recall@1 (+5.2, p 0.036). It also holds the answer within 2,000 and 4,000 tokens more
      often than BM25 (+8.6 and +4.9 points, both significant).
    - The grid's `h6/hybrid:bge-small+article` reaches 95.1% (+3.8, p 0.013), still under the
      margin. Most of its lead over ExactDocs' own `h6` search (+1.1, p 0.22, not significant)
      comes from the neighbouring chunks it returns with each hit, which also make it lose within
      every token budget. Embedding the title and heading path changes nothing measurable there,
      and the fusion is the same.
    - **bge-base** (`BAAI/bge-base-en-v1.5`) at `default` reaches 94.0% (+2.6, p 0.12) and 76.8%
      recall@1 (+6.0, p 0.016), against 92.9% and 76.4% for bge-small on the same machine. It
      takes about twice as long to embed the corpus (3,147 s against 1,550 s) and is about 3 times
      the size. The local embedding model stays bge-small.
    - The grid's own bge-base search scored 89.9% because it neither embeds the title and heading
      path nor groups by article; made like ExactDocs' search it scores 94.4%.
- **The cross-encoder** MiniLM does not improve the search it reranks, at any chunking it ran at.
    - Over BM25 at `default` it scores 92.6% recall@5 against 94.2% (p 0.20) and 78.1% recall@1
      against 76.5% (p 0.48). At `h2` it lowers both significantly.
    - Over hybrid search at `default` it lowers recall@5 by 2.7 points (p 0.019) and recall@1 by
      4.5 (p 0.026).
    - In November it put the answer first more often than BM25 (76.4% against 70.8%, p 0.04). Since
      then BM25 has improved (#800) and MiniLM's order has stayed almost the same
      ([What it found](../evals/retrieval-runs.md#what-it-found)).
- **Which reranker (#744).** On the golden set's held-out part (313 answerable questions), over
  the first 32 chunks at `default` of the BM25 shipped now, `gte-reranker-modernbert-base` puts the
  answer first for 87.9% of the questions (+10.2 points, p < 0.001) and in the first five for 97.1%
  (+3.2, p < 0.001). `bge-reranker-v2-m3` reaches 82.4% (+4.8, p 0.048) and 94.9% (+1.0, p 0.42).
  Both ran behind TEI on a GB10's GPU, where a whole search takes 219 and 322 ms (p50), 303 and
  453 ms (p95), against 53 and 70 ms without a reranker
  ([Through TEI on a GPU](retrieval/variants.md#through-tei-on-a-gpu-744)).
    - On the 133 questions the part had before, over the BM25 from before #800, it reached 83.5%
      (+13.5, p 0.002) and 97.0% (+3.8, p 0.031), against 76.7% and 94.0% for MiniLM.
    - ExactDocs runs it in process as `local:Alibaba-NLP/gte-reranker-modernbert-base`; its own
      search reaches the same 83.5% and 97.0%. The 8-bit `-int8` reaches 83.5%
      (+13.5, p < 0.001) and 96.2% with fastembed 0.10.0 (80.5% and 95.5% with 0.9.1, not a
      significant difference).
    - It is slow on a CPU: 19.3 s per search (p50) for the full model and 10.4 s for the 8-bit one
      on an M1 Pro's CPU, 21.6 s and 8.4 s on 2 Grace cores, where MiniLM takes 2.5 s
      ([Which cross-encoder](../search/reranking.md#which-cross-encoder)). On a small CPU the
      search times out waiting for it and keeps BM25's order, so leave reranking off there.
    - **It does not become the `local` default.** The rule is recall@5: 3.2 points is under the
      5-point margin, though rank 1 gains 10.2 points. Reranking stays off unless configured, and
      the default model `exactdocs models pull` fetches stays MiniLM. No default changed, so no
      decision record was written.

- **A decision model as the judge (#1101)** is not recommended on your own GPU. `nimble` (9B, in
  Ollama) over 24 candidates puts the answer first for 88.5% of the 313 questions (+10.9, p < 0.001)
  and in the first five for 96.5% (+2.6, p 0.012). That does not differ significantly from
  `gte-reranker-modernbert-base` (p 0.76 and 0.25), and a search takes 7.2 s (p50) against 0.22 s
  ([An open decision model](retrieval/variants.md#an-open-decision-model-in-ollama-1101)).

## Hosted models

The `hosted` row of the table above is still empty: it comes from the recorded retrieval run, and
no hosted configuration is in it. Hosted rerankers were measured apart from it, on the
133 answerable questions the held-out part had then, over the first 32 chunks at `default` of the
BM25 from before #800
([Rerankers, the query and result size](retrieval/variants.md#rerankers-735)).

**Hosted reranker.** Where an operator turns reranking on with a hosted model, use either of the
two measured:

- **`jina-reranker-v3`** through the Cohere-compatible reranker, with Jina's base URL
  ([Reranker](../search/reranking.md#reranker)): first result right for 87.2% (+17.3 points,
  p < 0.001), recall@5 97.7% (+4.5, p 0.016), 0.6 s per search (p50). It read about 11,000 tokens
  per search, and the API reports no price. It was measured through Jina's API, not through
  ExactDocs' reranker.
- **An LLM judge** (`claude-haiku-5.5`), with `rerank_with = "judge"`
  ([LLM judge](../search/reranking.md#llm-judge)): first result right for 92.5% (+22.6, p < 0.001),
  recall@5 97.7% (+4.5, p 0.016), 2.9 s per search (p50), about $1.86 per 1,000 searches, counted
  against the spend limits. It ran with ExactDocs' judge instructions, each candidate cut at
  3,000 characters where ExactDocs cuts at 2,000.

Neither becomes a default: 4.5 points of recall@5 is under the 5-point margin, the rule that keeps
the local reranker off too. The judge's lead at rank 1 (92.5% against 87.2% for Jina's and 83.5%
for `gte-reranker-modernbert-base`) is not a reason to prefer it yet: each reranker was tested
against BM25 only, not against the others, and agents wrote the golden cases, so a language-model
judge may be helped by agreeing with how the expected sections were chosen. TypeSafe's Jev, the
hosted System One decision model (#738), has no scores: a run needs a key. The open model measured
through the same API ([above](#local-models)) says nothing about how Jev ranks.

!!! warning "Not measured yet"
    No hosted embedding model, HyDE or agentic configuration has run on the golden set. A run of
    the manual *Retrieval eval (real providers)* workflow (`eval-providers.yml`) with the
    `benchmark` input ticked produces the numbers.

Until then, the local recommendation applies to them.[^agent-results]

[^agent-results]: The first [agent results](agent/index.md), open-weight agents on Ollama Cloud with
    ExactDocs on BM25, measure the agent, not a hosted retrieval model.

## Result size

What a search returns by default, measured on the held-out part as whole chunks, estimated tokens
(characters / 4) per question ([How little a search can return](retrieval/variants.md#how-little-a-search-can-return-734);
decision: [Smaller search results by default](../decisions/result-size.md)):

| Configuration | Default size | tokens / question | recall@1 | recall@5 | MRR |
|---|---|---:|---|---|---|
| BM25, before #734 | 10 chunks | 3,435 | 69.9% | 93.2% | 0.798 |
| BM25, `query-docs` | 3,000 tokens | 2,436 | 69.2% | 91.7% | 0.786 |
| BM25, `search_docs` | 5 results | 1,626 | 69.2% | *89.5%* | *0.779* |
| a reranker (`gte-reranker-modernbert-base`) | 3 results, or 1,000 tokens in `query-docs` | 971 / 783 | **80.5%** / **79.7%** | 92.5% / 90.2% | **0.863** / 0.847 |

Against BM25's ten chunks: **bold** significantly better, *italic* significantly worse. A caller
can still pass a `limit` up to 50, and an operator can set `EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET`.

## Known weak spots

Each names the issue whose benchmark found it; none has an issue of its own yet.

- **No "no answer" signal.** `search_docs` returned results for all 54 unanswerable cases in
  every configuration (0% empty), so an agent cannot tell from the results that a version's docs
  do not cover its question. Scores are comparable only within one search and no mode applies a
  relevance threshold. Found by the retrieval benchmark (#347). A search reranked by a model with a
  measured threshold now says so with `retrieval.weak_match` (#747,
  [Weak matches](../search/weak-matches.md)); without a reranker there is still no signal.
- **Multi-page answers.** On `cross-page` questions one page of the answer usually comes back and
  the others often do not (section recall@5 27 points below recall@5 for BM25 and 21 for hybrid at
  `default`). Found by #347.
- **Importer problems in the corpus.** Zod v4's MDX pairs code fences wrongly and hides 60
  headings, MkDocs admonitions and tabs are read as code blocks, and Pydantic v1's includes stay unexpanded. Found by the golden set (#345)
  and measured by the ingestion benchmark (#346).
- **Cases reviewed by an agent only.** The golden set was written and checked by agents (#345);
  an independent agent review of 90 cases found 25.6% of them wrong in some way and fixed them
  (#490, [Golden set](golden-set.md)), but no person has reviewed them. The intervals measure
  sampling noise only (which cases happen to be in the set), not mistakes in the cases.
- **Gaps in the matrix.** Every hosted configuration except the two rerankers is unmeasured
  (#347, #735).
- **Rerankers and result size (#732, #734, #735).** On the golden set's held-out part a current
  reranker over BM25's first 32 chunks lifts rank 1 by 13.5 points
  (`gte-reranker-modernbert-base`, p 0.002) to 22.6 (an LLM judge), and lets a search return
  three chunks, 28% of today's text, with no metric significantly worse
  ([Rerankers, the query and result size](retrieval/variants.md)). Nothing ships from it yet.
- **Eval-only variants.** The grid's best variant, hybrid on bge-small at `h6` grouped by
  article, led BM25 at `default` by 3.8 points of recall@5 (p 0.013) in November, under the 5-point
  margin, and loses within every token budget
  ([Windows and baselines](retrieval/grid-variants.md)). Most of its lead comes from returning
  each hit's neighbouring chunks ([The local default decided](retrieval/local-default.md)). It does not
  change a default. Since #824 the grid's BM25 ranks with the index ExactDocs ships. No row
  this page cites moved: the grid's eval-only BM25 cells that ran again (+1.5 to +4.5 points of
  recall@5) are on [Rank 1](retrieval/rank-one.md) and [Windows and
  baselines](retrieval/grid-variants.md), and the hybrid cells above still fuse the old BM25
  ranking until they are embedded again.
