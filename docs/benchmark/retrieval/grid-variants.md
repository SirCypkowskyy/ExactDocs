# Windows and baselines (#494)

!!! abstract "TL;DR"
    - A keyword grep over the raw Markdown finds the answer in the top 5 in 55.8% of the cases;
      ExactDocs' BM25 does in 91.4%. Fixed windows with BM25 land in between: 75.7% at 256 tokens,
      80.9% at 512.
    - Heading chunks at `h6` with hybrid search on bge-small, grouped by article, beat the shipped
      default on recall@1 (+5.2 points, p 0.044) and recall@5 (+3.8, p 0.013). They return 5,297
      tokens per question against 3,464, and they lose within every token budget.
    - The fixed-window RAG baseline (dense search on 256-token windows) gets 70.8%, 4.9 points
      below BM25 on those windows. Hybrid search on windows gets 77.5% to 81.3%, still 10 to 14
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
| Recorded | 27 and 28 November 2026; the RAG baseline, the hybrid window cells and both bge-base cells on 29 November, for #494; the two BM25 window cells again on 17 December, for #824 |
| Golden set | `sha256:100484c7ccdb1b89`, the same as the [retrieval results](index.md) |
| Machine | self-hosted runner VMs (Linux aarch64, 2 vCPUs), with no provider; the 29 November cells on an Apple-silicon Mac (10 CPUs, CPU only), which put the report together, so its environment line names the Mac |
| Commands | `just retrieval-grid --cells 'h6/hybrid:bge-small+parent,h6/hybrid:bge-small+article'` on one VM (3 h 35 min); then `--cells 'grep,window-256+64/bm25,window-512+128/bm25,h6/hybrid:bge-small+*'` on another, which took the first VM's cells and ran the rest in 2 min 25 s |

!!! note "BM25 rows run again with the shipped index (#824)"
    Until #824 the grid's BM25 used its own four-column FTS5 table with the weights from before
    #800 and matched every term whole. It now builds the table from `FTS_COLUMNS` and
    `FTS5_TABLE` and matches with `fts_match`, as ExactDocs' index does. On 17 December 2026 the
    two BM25 window cells ran again on an Apple-silicon Mac (10 CPUs), on this report's golden set
    and pinned commits; every other cell is kept from the recorded run (`resumed` in the report).

    | Cell | recall@1 | recall@5 | recall@10 | MRR | within 1,000 tokens |
    |---|---|---|---|---|---|
    | `window-256+64/bm25` | 39.3% → 41.2% (+1.9) | 71.2% → 75.7% (+4.5) | 79.0% → 80.5% (+1.5) | 0.527 → 0.557 | 63.7% → 68.9% (+5.2) |
    | `window-512+128/bm25` | 48.3% → 50.9% (+2.6) | 77.5% → 80.9% (+3.4) | 84.6% → 87.3% (+2.6) | 0.605 → 0.633 | 51.7% → 53.6% (+1.9) |

    The wrong-version rate of `window-256+64/bm25` went from 0.9% to 1.6%: texts that cross
    sections, which the text scorer places in another version. Both cells stay significantly
    below the default (p < 0.001). The hybrid window cells and `default/hybrid:bge-small` still
    fuse the old BM25 ranking: running them again means embedding the corpus with the local
    models, hours on this machine, and is left for a later run. The app cells (`bm25@default`,
    `hybrid:bge-base-en-v1.5@default`) are ExactDocs itself and did not move.

`default/hybrid:bge-small` is the grid's own hybrid search at `default`, the control of both `h6`
cells. Embedding the corpus for it with bge-small took 6,002 s (1 h 40 min) on 2 vCPUs, and
6,724 s for `h6`.

**What it shows:**

- **The baselines set a low floor.** Grep returns twice the text of BM25 (7,301 tokens per
  question against 3,464) and still finds the answer in the top 10 in only 66.7% of the cases.
  Within 1,000 tokens it holds the answer in 30.0%, BM25 in 43.1%.
- **Windows lose to heading chunks.** With BM25, windows of 256 and 512 tokens score 10 to 16
  points of recall@5 below `default`, both p < 0.001. A small window puts the answer earlier in
  the text, so the 256-token windows hold it within 1,000 tokens more often (68.9%, p < 0.001).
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
  256-token windows, gets 70.8% recall@5, against 75.7% for BM25 on the same windows. Hybrid search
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

!!! note "Not run"
    The hosted embedding cell (`hybrid:hosted`): it needs a paid run, which was not made, so nothing
    here says how a hosted embedding model compares, and #494 is closed without it. To measure
    one, configure it and run the cell with `--allow-providers`
    ([App cells](../../evals/retrieval-grid.md#app-cells)). Hosted rerankers were measured
    outside the grid ([Rerankers](variants.md), #743). The `Retrieval grid` workflow
    (`retrieval-grid.yml`) runs the local cells by hand.

    The cross-encoder at `default` is in the [retrieval results](index.md), not here.

## Every table

The tables, written by `just bench-pages` from the report, are on
[Windows and baselines: every table](grid-variants-tables.md).
