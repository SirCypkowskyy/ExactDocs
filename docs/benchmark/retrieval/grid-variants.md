# Windows and baselines (#494)

!!! abstract "TL;DR"
    - A keyword grep over the raw Markdown finds the answer in the top 5 in 55.8% of the cases;
      ExactDocs' BM25 does in 91.4%. Fixed windows with BM25 land in between: 71.2% at 256 tokens,
      77.5% at 512.
    - Heading chunks at `h6` with hybrid search on bge-small, grouped by article, beat the shipped
      default on recall@1 (+5.2 points, p 0.044) and recall@5 (+3.8, p 0.013). They return 5,297
      tokens per question against 3,464, and they lose within every token budget.
    - The fixed-window RAG baseline (dense search on 256-token windows) gets 70.8%, about the
      same as BM25 on those windows. Hybrid search on windows gets 77.5% to 81.3%, still 10 to 14
      points below the default.
    - ExactDocs' own hybrid search on bge-base at `default` beats the default on recall@1 (+6.0,
      p 0.016), MRR and nDCG@10, but not on recall@5 (94.0%, +2.6, p 0.12), so it does not
      change the local default ([The local default decided](local-default.md), #684).

The [retrieval grid](../../evals/retrieval-grid.md) cells that the
[rank-1 run](rank-one.md) did not cover: the plain baselines, fixed token windows with overlap, and
small heading chunks with hybrid search widened to their parent section or grouped by article.
Every cell is tested against the shipped default (BM25 at `default`), and each variant against its
control.

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval-grid-variants.json` |
| Recorded | 27 and 28 November 2026; the RAG baseline, the hybrid window cells and both bge-base cells on 29 November, for #494 |
| Golden set | `sha256:100484c7ccdb1b89`, the same as the [retrieval results](index.md) |
| Machine | self-hosted runner VMs (Linux aarch64, 2 vCPUs), with no provider; the 29 November cells on an Apple-silicon Mac (10 CPUs, CPU only), which put the report together, so its environment line names the Mac |
| Commands | `just retrieval-grid --cells 'h6/hybrid:bge-small+parent,h6/hybrid:bge-small+article'` on one VM (3 h 35 min); then `--cells 'grep,window-256+64/bm25,window-512+128/bm25,h6/hybrid:bge-small+*'` on another, which took the first VM's cells and ran the rest in 2 min 25 s |

`default/hybrid:bge-small` is the grid's own hybrid search at `default`, the control of both `h6`
cells. Embedding the corpus for it with bge-small took 6,002 s (1 h 40 min) on 2 vCPUs, and
6,724 s for `h6`.

**What it shows:**

- **The baselines set a low floor.** Grep returns twice the text of BM25 (7,301 tokens per
  question against 3,464) and still finds the answer in the top 10 in only 66.7% of the cases.
  Within 1,000 tokens it holds the answer in 30.0%, BM25 in 43.1%.
- **Windows lose to heading chunks.** With BM25, windows of 256 and 512 tokens score 14 to 20
  points of recall@5 below `default`, both p < 0.001. A small window puts the answer earlier in
  the text, so the 256-token windows hold it within 1,000 tokens more often (63.7%, p < 0.001).
  Within 4,000 tokens both fall behind again. Windows cut code blocks 3,275 times at 256 tokens
  and 1,467 times at 512; the heading chunker cuts them 4 times.
- **`h6` with hybrid search and article grouping scores best here, with more text.** It beats
  its control on every rank metric (recall@1 +10.5, p < 0.001) and the shipped default on
  recall@1, recall@5, MRR and nDCG@10. The recall@5 lead is under the benchmark's 5-point margin
  ([Method](../method/index.md)). It returns 1.5 times the context, and loses within 1,000,
  2,000 and 4,000 tokens (-18.4, -15.7 and -7.9 points). ExactDocs' own hybrid search at `h6`
  scored 94.0% recall@5, not significantly above the default (p 0.12,
  [Every result](results.md)). Most of its lead comes from the neighbouring chunks it returns
  ([The local default decided](local-default.md), #656).
- **Embedding windows does not close the gap.** The RAG baseline, dense search alone on
  256-token windows, gets 70.8% recall@5, as BM25 on the same windows does (71.2%). Hybrid search
  on 256-token windows gets 77.5%, on 512-token windows 81.3%, and 80.9% with the title and
  heading path embedded in front of each 256-token window. All of them stay 10 to 21 points below
  the default on recall@5 (p < 0.001). They hold the answer within 1,000 tokens more often than
  BM25 (up to +30.7 points), as the grid's own hybrid search at `default` does by more (+39.0)
  with the answer in the top 5 as often as the default. Embedding the 256-token windows took
  1,007 s on the Mac; the 512-token windows 1,268 s.
- **bge-base helps ExactDocs' own hybrid search at rank 1.** `hybrid:bge-base-en-v1.5` at
  `default` gets 76.8% recall@1 against BM25's 70.8% (p 0.016), MRR +0.046 (p 0.0076) and
  nDCG@10 +0.042 (p 0.0053). Its recall@5 of 94.0% is 2.6 points above the default, not
  significant and under the 5-point margin. The grid's own `default/hybrid:bge-base` gains
  nothing over its bge-small form (89.9% recall@5 against 90.6%). Embedding took 3,147 s and
  2,516 s on the Mac. It does not change the local embedding model
  ([The local default decided](local-default.md), #684).
- **Widening `h6` hits to their parent** adds 3.0 points of recall@5 over the control (p 0.0039)
  but returns 11,958 tokens per question.

!!! note "Not run yet"
    Every hosted embedding model and reranker: no provider is configured (#494). The
    `Retrieval grid` workflow (`retrieval-grid.yml`) runs the local cells by hand.

    The cross-encoder at `default` is in the [retrieval results](index.md), not here.

## Every table

The tables, written by `just bench-pages` from the report, are on
[Windows and baselines: every table](grid-variants-tables.md).
