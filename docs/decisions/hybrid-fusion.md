# Hybrid fusion and the query instruction

!!! abstract "TL;DR"
    - When ExactDocs fuses hybrid search itself (the database backends), it now uses a convex
      combination: each half's scores scaled to 0..1, weighed evenly. It replaces reciprocal rank
      fusion with `k` 60.
    - A local model whose card asks for a query instruction (bge, arctic-embed, mxbai) gets it in
      front of the query. Chunks get none, so nothing is embedded again.
    - Measured in the app on the golden set's held-out part with `BAAI/bge-small-en-v1.5`: both
      together put the answer first for 79.0% against 75.9% before (p 0.18) and 69.9% for BM25
      (p 0.007, where RRF had p 0.064). nDCG@10 rises from 0.767 to 0.789 (p 0.033).
    - Native hybrid backends keep their own fusion.

| | |
|---|---|
| **Status** | Accepted, 2026-12-11 |
| **Scope** | `convex_fusion` and `convex_fusion_across_manifests` (`retrieval/use_cases/_rules`), `HybridPipeline` and the search across libraries; `LOCAL_QUERY_INSTRUCTIONS` and the local embeddings adapter |
| **Issue** | #745, from #743's measurements |
| **Decided by** | The owner's rule for choices in E16: the best retrieval quality that does not make ExactDocs harder to set up |

## Context

#743 measured both changes outside the app, with sentence-transformers on a GPU
([Rerankers, the query and result size](../benchmark/retrieval/variants.md#hybrid-search-and-fusion)).
#745 measured them again with the app's own hybrid search (fastembed on the CPU, SQLite and
sqlite-vec), on the same 133 answerable held-out questions.

## Decision

**Convex fusion.** A chunk scores `0.5 × vector + 0.5 × BM25`. Each half's scores (BM25's, and
the cosine similarity) are first scaled to 0..1 over that half's best 50, and a chunk missing
from a half scores 0 there. Ties go to BM25's order. The weight was chosen on the tuning part
(0.3, 0.5 and 0.7) and is `FUSION_WEIGHT`. It is not a setting: no measurement asks for one.

**The query instruction.** Each model card's instruction, copied verbatim
([Local models](ai-retrieval/local-models.md#what-is-put-in-front-of-a-query-745)).

### The measurement

| Hybrid on bge-small, held-out part | recall@1 | recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|
| BM25 at `default` | 69.9% | 93.2% | 0.798 | 0.752 |
| RRF, no instruction (before) | 75.9% | 92.5% | 0.830 | 0.767 |
| RRF, instruction | 75.9% | 93.2% | 0.834 | 0.774 |
| convex, no instruction | 77.4% | 94.7% | 0.847 | 0.787 |
| **convex, instruction (now)** | **79.0%** | 94.0% | **0.851** | **0.789** |

Paired tests (McNemar mid-p for recall, a permutation test for MRR and nDCG@10):

- convex against RRF, both with the instruction: recall@1 +3.0 points (6 gained, 2 lost,
  p 0.18), MRR +0.017 (p 0.15), nDCG@10 +0.015 (p 0.14). Without the instruction: +1.5
  (p 0.51), nDCG@10 +0.020 (p 0.057).
- now against before: recall@1 +3.0 (p 0.18), MRR +0.021 (p 0.09), nDCG@10 +0.022 (p 0.033).
- now against BM25: recall@1 +9.0 (16 gained, 4 lost, p 0.007), MRR +0.052 (p 0.006), nDCG@10
  +0.037 (p 0.037). Before, against BM25: +6.0 (p 0.064).
- The instruction alone moves little in the fused search: +0.0 with RRF, +1.5 with convex
  (p 0.38).

At rank 1 the app's numbers equal #743's sentence-transformers run for RRF and for convex with the
instruction (75.9% and 79.0%).

Head to head, convex fusion is ahead on every metric with and without the instruction, on this
part and on the tuning part (#743: 79.1% against 76.9% at rank 1), but no single test is
significant: 133 questions cannot confirm 3 points
([Golden set](../benchmark/golden-set.md#tuning-and-held-out-parts)). It was adopted because it
costs nothing to set up, latency is the same (p50 81 ms against 77 ms on this Mac), and it is the
only hybrid configuration measured that beats BM25 significantly at rank 1.

## Considered options

- **Keep RRF and only add the instruction.** Rejected: the instruction alone left rank 1 where it
  was.
- **A setting for the fusion or its weight.** Rejected: one more knob, with no measurement where
  another choice wins.
- **Instructions for models that also prefix passages** (e5, nomic-embed). Rejected: every chunk
  would have to be embedded again.

## Consequences

- A hybrid hit's `score` is now between 0 and 1 instead of RRF's (0.033 at most). Scores only
  compare within one search, so no client should depend on their size.
- The agentic answer cache embeds a question only to confirm a cached one its words already
  match. Questions cached before this change were embedded without the instruction, and the
  shared instruction brings two questions' vectors a little closer; the word match still has to
  pass first, so a wrong hit needs nearly the same words.
- How it was run: `just retrieval-bench --offline --part held-out --chunkings default --configs
  'bm25,hybrid:bge-small-en-v1.5'` on an Apple M1 Pro (10 CPUs) with no provider, the four arms
  in one run on one embedded corpus (14 minutes of embedding, 2.28 million tokens); the RRF and
  no-instruction arms by a switch kept out of the code. The shipped code, run again the same way,
  gave every question the rank the convex-with-instruction arm gave it.
