# The local default decided (#656, #684)

!!! abstract "TL;DR"
    - Two grid results led BM25 at `default` on some metrics: hybrid search at `h6` grouped by
      article, and ExactDocs' hybrid search on bge-base. Both ran again here, on one machine, next
      to ExactDocs' own search at `h6` and on bge-small.
    - Neither clears the 5-point margin on recall@5, so the local default stays BM25 at `default`
      ([Recommended defaults](../defaults.md#local-models)).
    - The grid's `h6` cell beats ExactDocs' own `h6` hybrid search by 1.1 points of recall@5
      (p 0.22, not significant), mostly because it returns each hit's neighbouring chunks too.
      Without them it scores 94.4% against 94.0%.
    - The grid's own bge-base search (89.9%) lags ExactDocs' (94.0%) because it neither groups by
      article nor embeds the title and heading path. Made like ExactDocs' search, it scores 94.4%.

| | |
|---|---|
| Report | `packages/exactdocs/evals/results/retrieval-grid-defaults.json` |
| Recorded | 29 November 2026, for #656 and #684 |
| Golden set | `sha256:100484c7ccdb1b89`, the same as the retrieval run of 26 and 27 November 2026 |
| Machine | Apple M1 Pro (10 CPUs), macOS, on CPU, with no provider |
| Commands | below |

```bash
just retrieval-grid --offline --out reports/grid-656 \
  --cells 'hybrid:bge-small-en-v1.5@h6,h6/hybrid:bge-small+*article*'
just retrieval-grid --offline --out reports/grid-656 \
  --cells 'hybrid:bge-small-en-v1.5@h6,h6/hybrid:bge-small+*article*,hybrid:bge-small-en-v1.5@default,hybrid:bge-base-en-v1.5@default,default/hybrid:bge-base+context-embedded+article-hits'
```

The second command resumed the first one's cells. Two cells were taken from the #494 run
recorded on this same Mac a few hours earlier
([Windows and baselines](grid-variants.md)): `hybrid:bge-base-en-v1.5@default` and
`default/hybrid:bge-base`. Their cell keys match, so the grid resumed them. Every other cell ran
here, including `h6/hybrid:bge-small+article`, whose earlier result came from a 2-vCPU VM. It
scores the same here. Other jobs may have shared the CPUs, so latencies and index seconds are
rough. The run started before the new cells of `matrix.yaml` were committed, so it recorded
`4a99d87-dirty`. The report now names `c5d7955`, the commit that added those cells on top of
`4a99d87`. Its `matrix.yaml` gives the report's grid fingerprint (`sha256:64e47e105fba1be5`).

## The `h6` hybrid cell (#656)

Against BM25 at `default`, recall@5, on the 267 answerable cases:

| configuration | recall@5 | vs default | recall@1 | within 1,000 / 2,000 / 4,000 tokens | context tokens / q |
|---|---|---|---|---|---|
| `bm25` at `default` (shipped) | 91.4% | - | 70.8% | 43.1% / 71.5% / 89.5% | 3,464 |
| `hybrid:bge-small-en-v1.5` at `h6` (ExactDocs) | 94.0% | +2.6, p 0.12 | 76.0% (+5.2, p 0.036) | 46.8% / **80.2%** / **94.4%** | 2,745 |
| `h6/hybrid:bge-small+article` (grid) | 95.1% | **+3.8**, p 0.013 | 76.0% (+5.2, p 0.044) | **25.1%** / **55.8%** / **81.7%** | 5,281 |

Bold: significant at 5% (McNemar, mid-p). Within a budget, ExactDocs' `h6` hybrid search holds the
answer more often than the default at 2,000 and 4,000 tokens; the grid's cell less often at every
budget, because it returns 1.5 times the text.

**Where the two differ.** Each grid cell below changes one thing on the way from the grid's cell to
ExactDocs' own search:

| cell | what it changes | recall@5 | against its control |
|---|---|---|---|
| `h6/hybrid:bge-small+article` | the grid's cell | 95.1% | - |
| `h6/hybrid:bge-small+article-hits` | no neighbouring chunks | 94.4% | -0.8, p 0.25 |
| `h6/hybrid:bge-small+context-embedded+article` | title and heading path embedded | 95.5% | +0.4, p 0.69 |
| `h6/hybrid:bge-small+context-embedded+article-hits` | both: the closest to ExactDocs' search | 94.4% | -1.1 against the one above, p 0.12 |
| `hybrid:bge-small-en-v1.5@h6` | ExactDocs itself | 94.0% | -1.1 against the grid's cell, p 0.22 |

- **Neighbouring chunks.** The grid groups the top 10 hits by article and adds one chunk on either
  side of each hit (`ARTICLE_NEIGHBOURS`). ExactDocs groups the same top 10 chunks and adds
  nothing ([MCP](../../mcp/index.md)). The text scorer counts a case when a returned text holds
  the answer, so a neighbour that holds it counts. That is most of the gap, and it is also why
  the cell returns 5,281 tokens per question instead of about 2,700.
- **Embedding input.** ExactDocs embeds the title, the heading path and the text (input format
  1); the grid's cell embeds the text alone. At `h6` that changes nothing measurable.
- **Fusion.** The same on both sides: BM25 over SQLite FTS5 with ExactDocs' column weights, the
  50 best of each half, fused by `reciprocal_rank_fusion` with k = 60. The benchmark uses the
  default `database` vector backend; LanceDB's native hybrid search is not measured here.
- **Scoring.** What remains, 94.4% against 94.0%, is one case. ExactDocs' cell is scored by
  chunk ID and the grid's by the text it returns, and the two embed slightly different headers
  (`title > path` against the title and the path on lines of their own).

The grid's cell finds what ExactDocs' search finds and returns more text with each result. It
does not become a default. Returning neighbouring chunks is not proposed either, since the default
holds the answer within 1,000 to 4,000 tokens more often.

## bge-base (#684)

ExactDocs' hybrid search on both local models at `default`, on this machine:

| configuration | recall@5 | vs default | recall@1 | MRR | within 1,000 / 2,000 / 4,000 tokens | embedding the corpus |
|---|---|---|---|---|---|---|
| `bm25` at `default` (shipped) | 91.4% | - | 70.8% | 0.796 | 43.1% / 71.5% / 89.5% | - |
| `hybrid:bge-small-en-v1.5` | 92.9% | +1.5, p 0.36 | **76.4%** (+5.6, p 0.02) | **0.835** | 42.7% / 73.8% / 90.6% | 1,550 s |
| `hybrid:bge-base-en-v1.5` | 94.0% | +2.6, p 0.12 | **76.8%** (+6.0, p 0.016) | **0.842** | 46.1% / 73.4% / 92.1% | 3,147 s |

Bold: significantly better than the default. Index seconds are the whole golden corpus embedded on
CPU, about twice as long for bge-base. The bge-base cell is the #494 run on this Mac, resumed.

bge-base leads bge-small by 1.1 points of recall@5 (3 cases) and 0.4 of recall@1. Neither model
clears the margin against BM25, and neither holds the answer within a token budget significantly
more often than BM25.

**Why the grid's bge-base search scored lower.** `default/hybrid:bge-base` (89.9%) embeds the text
alone and returns one chunk per result. ExactDocs embeds the title and heading path and groups by
article. Made like ExactDocs' search, `default/hybrid:bge-base+context-embedded+article-hits` scores
94.4%, +4.5 points over the grid's cell (p < 0.001), against ExactDocs' 94.0%. Against BM25 at
`default` it is +3.0 (p 0.078), so it does not clear the margin either. Grouping by
article alone adds 3.0 points with bge-small
(`hybrid:bge-small-en-v1.5@default` against its `+by-chunk` control, p 0.0039).

## Every table

The tables, written by `just bench-pages` from the report, are on
[The local default decided: every table](local-default-tables.md).
