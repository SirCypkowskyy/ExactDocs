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
| Golden set | `sha256:100484c7ccdb1b89`, the same as the [retrieval results](index.md) |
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
rough. The report names the commit with `-dirty` because the new cells of `matrix.yaml` were not
committed yet when it ran.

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
94.4%, +4.5 points over the grid's cell (p < 0.001), against ExactDocs' 94.0%. Grouping by
article alone adds 3.0 points with bge-small
(`hybrid:bge-small-en-v1.5@default` against its `+by-chunk` control, p 0.0039).

## Every table

`just bench-pages` writes these from the report.

<!-- bench:retrieval-grid-defaults -->
- Golden set: 321 cases, fingerprint `sha256:100484c7ccdb1b89`; ExactDocs commit `4a99d87208714e9d1df37a69735c05a2929b7829-dirty`, Python 3.14.8, Darwin arm64, 10 CPUs.

#### Every configuration

| configuration | chunking | budget | status | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | wrong version | unanswerable clean / no answer | answerable empty | p50 ms | p95 ms | tokens/q | USD/1000q | index s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | none | ran | 70.8% [65.2, 76.4] | 91.4% [88.0, 94.4] | 93.6% [90.6, 96.2] | 0.796 [0.755, 0.836] | 0.757 [0.721, 0.793] | 0 | 100.0% / 0.0% | 0.0% | 42.8 | 51.8 | 0 | 0.0000 | - |
| `hybrid:bge-small-en-v1.5` | `default` | local | ran | 76.4% [71.2, 81.3] | 92.9% [89.5, 95.9] | 93.6% [90.6, 96.2] | 0.835 [0.797, 0.872] | 0.790 [0.754, 0.825] | 0 | 100.0% / 0.0% | 0.0% | 76.1 | 94.7 | 22 | 0.0000 | 1550 |
| `hybrid:bge-small-en-v1.5@default+by-chunk` | `default` | local | ran | 64.4% [58.8, 70.0] | 89.9% [86.1, 93.3] | 93.6% [90.6, 96.2] | 0.755 [0.714, 0.797] | 0.749 [0.712, 0.785] | 0 | 100.0% / 0.0% | 0.0% | 78.9 | 97.5 | 22 | 0.0000 | 1794 |
| `hybrid:bge-base-en-v1.5` | `default` | local | ran | 76.8% [71.5, 81.7] | 94.0% [91.0, 96.6] | 94.4% [91.8, 97.0] | 0.842 [0.805, 0.877] | 0.799 [0.765, 0.833] | 0 | 100.0% / 0.0% | 0.0% | 82.2 | 103.9 | 22 | 0.0000 | 3147 |
| `default/hybrid:bge-small` | `default` | local | ran | 65.9% [60.3, 71.5] | 90.6% [86.9, 94.0] | 94.0% [91.0, 96.6] | 0.765 [0.723, 0.805] | 0.755 [0.718, 0.791] | 0 | 100.0% / 0.0% | 0.0% | 29.1 | 38.5 | 22 | 0.0000 | 1273 |
| `default/hybrid:bge-base` | `default` | local | ran | 64.8% [58.8, 70.4] | 89.9% [86.1, 93.3] | 95.5% [92.9, 97.8] | 0.764 [0.722, 0.803] | 0.762 [0.726, 0.796] | 0 | 100.0% / 0.0% | 0.0% | 52.7 | 67.5 | 22 | 0.0000 | 2516 |
| `h6/hybrid:bge-small+article` | `h6` | local | ran | 76.0% [70.8, 80.9] | 95.1% [92.5, 97.4] | 95.9% [93.3, 98.1] | 0.844 [0.809, 0.879] | 0.803 [0.770, 0.835] | 0 | 100.0% / 0.0% | 0.0% | 32.1 | 45.5 | 22 | 0.0000 | 1473 |
| `hybrid:bge-small-en-v1.5` | `h6` | local | ran | 76.0% [70.8, 80.9] | 94.0% [91.0, 96.6] | 95.1% [92.5, 97.4] | 0.839 [0.803, 0.875] | 0.795 [0.761, 0.828] | 0 | 100.0% / 0.0% | 0.0% | 97.6 | 125.8 | 22 | 0.0000 | 1873 |
| `h6/hybrid:bge-small+article-hits` | `h6` | local | ran | 74.9% [69.7, 80.2] | 94.4% [91.4, 97.0] | 95.1% [92.5, 97.8] | 0.835 [0.797, 0.870] | 0.790 [0.756, 0.823] | 0 | 100.0% / 0.0% | 0.0% | 29.6 | 38.0 | 22 | 0.0000 | 1472 |
| `h6/hybrid:bge-small+context-embedded+article` | `h6` | local | ran | 75.3% [70.0, 80.2] | 95.5% [92.9, 97.8] | 95.5% [92.9, 97.8] | 0.839 [0.802, 0.874] | 0.798 [0.764, 0.831] | 0 | 100.0% / 0.0% | 0.0% | 31.9 | 43.2 | 22 | 0.0000 | 1514 |
| `h6/hybrid:bge-small+context-embedded+article-hits` | `h6` | local | ran | 74.2% [68.9, 79.4] | 94.4% [91.4, 97.0] | 94.4% [91.4, 97.0] | 0.828 [0.790, 0.864] | 0.784 [0.748, 0.817] | 0 | 100.0% / 0.0% | 0.0% | 29.5 | 39.4 | 22 | 0.0000 | 1513 |
| `default/hybrid:bge-base+context-embedded+article-hits` | `default` | local | ran | 76.8% [71.5, 81.7] | 94.4% [91.4, 97.0] | 94.8% [92.1, 97.4] | 0.847 [0.812, 0.881] | 0.799 [0.766, 0.832] | 0 | 100.0% / 0.0% | 0.0% | 52.2 | 66.9 | 22 | 0.0000 | 3559 |

In brackets: the 95% interval, a percentile bootstrap over the cases (10,000 resamples, seed 489).

#### Against the budget's default

Each result against its budget's default, on the answerable cases both answered: the difference (recall@k in points, MRR and nDCG@10 as scores), its paired bootstrap interval in brackets, and the p-value of McNemar's test (mid-p) for recall@k or of a sign-flip permutation test for MRR and nDCG@10. **Bold**: significant at 5%.

| configuration | chunking | budget | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| `hybrid:bge-small-en-v1.5` | `default` | local | `bm25` at `default` | **+5.6** [+0.8, +10.1], p 0.02 | +1.5 [-1.5, +4.5], p 0.36 | +0.0 [-3.0, +3.0], p 1 | **+0.040** [+0.006, +0.072], p 0.019 | **+0.033** [+0.003, +0.063], p 0.029 |
| `hybrid:bge-small-en-v1.5@default+by-chunk` | `default` | local | `bm25` at `default` | **-6.4** [-12.0, -1.1], p 0.025 | -1.5 [-4.5, +1.5], p 0.36 | +0.0 [-3.0, +3.0], p 1 | **-0.040** [-0.076, -0.005], p 0.029 | -0.008 [-0.041, +0.024], p 0.62 |
| `hybrid:bge-base-en-v1.5` | `default` | local | `bm25` at `default` | **+6.0** [+1.1, +10.9], p 0.016 | +2.6 [-0.4, +6.0], p 0.12 | +0.8 [-2.2, +3.8], p 0.63 | **+0.046** [+0.012, +0.080], p 0.0076 | **+0.042** [+0.011, +0.071], p 0.0053 |
| `default/hybrid:bge-small` | `default` | local | `bm25` at `default` | -4.9 [-10.9, +1.1], p 0.11 | -0.8 [-3.8, +2.2], p 0.63 | +0.4 [-2.6, +3.4], p 0.8 | -0.031 [-0.069, +0.006], p 0.1 | -0.002 [-0.034, +0.029], p 0.88 |
| `default/hybrid:bge-base` | `default` | local | `bm25` at `default` | -6.0 [-12.4, +0.0], p 0.06 | -1.5 [-4.9, +1.9], p 0.38 | +1.9 [-0.8, +4.9], p 0.21 | -0.032 [-0.073, +0.007], p 0.12 | +0.004 [-0.030, +0.038], p 0.81 |
| `h6/hybrid:bge-small+article` | `h6` | local | `bm25` at `default` | **+5.2** [+0.0, +10.1], p 0.044 | **+3.8** [+1.1, +6.7], p 0.013 | +2.2 [-0.8, +5.2], p 0.14 | **+0.049** [+0.015, +0.081], p 0.004 | **+0.046** [+0.017, +0.075], p 0.0028 |
| `hybrid:bge-small-en-v1.5` | `h6` | local | `bm25` at `default` | **+5.2** [+0.4, +10.1], p 0.036 | +2.6 [-0.4, +6.0], p 0.12 | +1.5 [-1.9, +4.9], p 0.38 | **+0.043** [+0.010, +0.076], p 0.01 | **+0.037** [+0.006, +0.067], p 0.017 |
| `h6/hybrid:bge-small+article-hits` | `h6` | local | `bm25` at `default` | +4.1 [-0.8, +9.0], p 0.11 | **+3.0** [+0.0, +6.0], p 0.049 | +1.5 [-1.5, +4.5], p 0.33 | **+0.039** [+0.006, +0.071], p 0.022 | **+0.033** [+0.004, +0.061], p 0.026 |
| `h6/hybrid:bge-small+context-embedded+article` | `h6` | local | `bm25` at `default` | +4.5 [-0.8, +9.7], p 0.092 | **+4.1** [+1.1, +7.5], p 0.012 | +1.9 [-1.1, +5.2], p 0.26 | **+0.043** [+0.008, +0.077], p 0.015 | **+0.040** [+0.010, +0.071], p 0.01 |
| `h6/hybrid:bge-small+context-embedded+article-hits` | `h6` | local | `bm25` at `default` | +3.4 [-1.9, +8.6], p 0.2 | +3.0 [+0.0, +6.0], p 0.064 | +0.8 [-2.2, +3.8], p 0.65 | +0.032 [-0.003, +0.067], p 0.067 | +0.026 [-0.004, +0.057], p 0.092 |
| `default/hybrid:bge-base+context-embedded+article-hits` | `default` | local | `bm25` at `default` | **+6.0** [+0.8, +10.9], p 0.021 | +3.0 [-0.4, +6.4], p 0.078 | +1.1 [-1.9, +4.1], p 0.48 | **+0.051** [+0.017, +0.086], p 0.0034 | **+0.042** [+0.011, +0.073], p 0.0097 |

#### Within a token budget

Recall within the first 1,000, 2,000 and 4,000 estimated tokens (characters / 4) of the text returned, the results read whole and in order: a case counts when the result that first answers it ends within the budget (#575). Cut: scored from the text only, the text cut at the budget, so the result the budget cuts counts when its part within the budget answers. Context: the estimated tokens of all the text returned per question (each chunk's content); to the first hit: up to and including the first result that answers. In brackets: the 95% interval. Against: the budget's default, the difference in points and the p-value of McNemar's test (mid-p), **bold** when significant.

| configuration | chunking | context tokens / q | tokens to first hit | within 1,000 | within 2,000 | within 4,000 | cut at 1,000 | cut at 2,000 | cut at 4,000 | against | 1,000 | 2,000 | 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bm25` | `default` | 3,464 [3,320, 3,614] | 1,444 [1,306, 1,588] | 43.1% [37.1, 49.1] | 71.5% [66.3, 76.8] | 89.5% [85.8, 92.9] | - | - | - | - | - | - | - |
| `hybrid:bge-small-en-v1.5` | `default` | 3,205 [3,069, 3,338] | 1,410 [1,283, 1,538] | 42.7% [36.7, 48.7] | 73.8% [68.5, 79.0] | 90.6% [86.9, 94.0] | - | - | - | `bm25` at `default` | -0.4 [-6.0, +5.2], p 0.9 | +2.2 [-2.2, +7.1], p 0.36 | +1.1 [-2.6, +4.5], p 0.54 |
| `hybrid:bge-small-en-v1.5@default+by-chunk` | `default` | 3,205 [3,069, 3,338] | 578 [499, 660] | 80.9% [76.0, 85.8] | 89.1% [85.4, 92.5] | 93.6% [90.6, 96.2] | - | - | - | `bm25` at `default` | **+37.8** [+31.5, +44.2], p < 0.001 | **+17.6** [+12.4, +22.9], p < 0.001 | **+4.1** [+0.4, +7.9], p 0.029 |
| `hybrid:bge-base-en-v1.5` | `default` | 3,173 [3,035, 3,308] | 1,381 [1,258, 1,508] | 46.1% [40.1, 52.1] | 73.4% [68.2, 78.6] | 92.1% [88.8, 95.1] | - | - | - | `bm25` at `default` | +3.0 [-2.2, +8.2], p 0.27 | +1.9 [-3.0, +6.7], p 0.44 | +2.6 [-0.8, +6.0], p 0.15 |
| `default/hybrid:bge-small` | `default` | 3,121 [2,986, 3,258] | 569 [489, 653] | 81.7% [76.8, 86.1] | 89.5% [85.8, 92.9] | 93.3% [90.3, 96.2] | 89.1% [85.4, 92.9] | 91.8% [88.4, 94.8] | 93.6% [90.6, 96.2] | `bm25` at `default` | **+38.6** [+32.2, +44.9], p < 0.001 | **+18.0** [+12.7, +23.2], p < 0.001 | **+3.8** [+0.4, +7.1], p 0.035 |
| `default/hybrid:bge-base` | `default` | 3,170 [3,033, 3,313] | 587 [508, 671] | 82.8% [78.3, 87.3] | 89.9% [86.1, 93.3] | 95.1% [92.5, 97.4] | 89.1% [85.4, 92.5] | 92.9% [89.9, 95.9] | 95.1% [92.5, 97.4] | `bm25` at `default` | **+39.7** [+33.3, +46.1], p < 0.001 | **+18.4** [+13.1, +23.6], p < 0.001 | **+5.6** [+2.2, +9.0], p 0.0015 |
| `h6/hybrid:bge-small+article` | `h6` | 5,281 [5,040, 5,518] | 2,125 [1,938, 2,314] | 25.1% [19.9, 30.3] | 55.8% [49.8, 61.8] | 81.7% [76.8, 86.1] | 53.9% [47.9, 59.9] | 77.5% [72.3, 82.4] | 92.1% [88.8, 95.1] | `bm25` at `default` | **-18.0** [-23.6, -12.4], p < 0.001 | **-15.7** [-21.3, -10.1], p < 0.001 | **-7.9** [-12.7, -3.0], p 0.0016 |
| `hybrid:bge-small-en-v1.5` | `h6` | 2,745 [2,621, 2,871] | 1,250 [1,146, 1,358] | 46.8% [40.8, 52.8] | 80.2% [75.3, 85.0] | 94.4% [91.4, 97.0] | - | - | - | `bm25` at `default` | +3.8 [-1.9, +9.4], p 0.18 | **+8.6** [+3.8, +13.9], p < 0.001 | **+4.9** [+1.5, +8.6], p 0.0094 |
| `h6/hybrid:bge-small+article-hits` | `h6` | 2,665 [2,541, 2,789] | 1,187 [1,086, 1,293] | 49.1% [43.1, 55.1] | 82.0% [77.1, 86.5] | 94.4% [91.4, 97.0] | 72.7% [67.4, 77.9] | 89.5% [85.8, 93.3] | 94.8% [92.1, 97.4] | `bm25` at `default` | **+6.0** [+0.4, +12.0], p 0.046 | **+10.5** [+5.6, +15.4], p < 0.001 | **+4.9** [+1.5, +8.2], p 0.0043 |
| `h6/hybrid:bge-small+context-embedded+article` | `h6` | 5,271 [5,034, 5,514] | 2,097 [1,910, 2,283] | 25.1% [19.9, 30.7] | 55.8% [50.2, 61.8] | 83.2% [78.3, 87.6] | 53.6% [47.6, 59.6] | 77.9% [73.0, 82.8] | 91.8% [88.4, 94.8] | `bm25` at `default` | **-18.0** [-24.0, -12.0], p < 0.001 | **-15.7** [-21.7, -10.1], p < 0.001 | **-6.4** [-11.2, -1.9], p 0.0096 |
| `h6/hybrid:bge-small+context-embedded+article-hits` | `h6` | 2,773 [2,647, 2,898] | 1,211 [1,109, 1,319] | 46.8% [40.8, 52.8] | 80.5% [75.7, 85.4] | 93.6% [90.6, 96.2] | 69.7% [64.0, 75.3] | 89.1% [85.4, 92.9] | 94.0% [91.0, 96.6] | `bm25` at `default` | +3.8 [-1.9, +9.4], p 0.2 | **+9.0** [+4.1, +14.2], p < 0.001 | **+4.1** [+0.8, +7.5], p 0.023 |
| `default/hybrid:bge-base+context-embedded+article-hits` | `default` | 3,154 [3,018, 3,290] | 1,343 [1,223, 1,465] | 46.1% [40.1, 52.1] | 76.0% [70.8, 81.3] | 92.1% [88.8, 95.1] | 70.4% [65.2, 76.0] | 86.9% [82.8, 91.0] | 94.4% [91.4, 97.0] | `bm25` at `default` | +3.0 [-2.6, +8.6], p 0.3 | +4.5 [-0.4, +9.4], p 0.072 | +2.6 [-1.1, +6.4], p 0.17 |

#### Against each variant's control

Each variant against the cell it varies (`against` in the grid file), on the answerable cases both answered: the difference (recall in points, MRR and nDCG@10 as scores), its paired bootstrap interval and the p-value (McNemar's test, mid-p, for recall; a sign-flip permutation test for MRR and nDCG@10). **Bold**: significant at 5%.

| cell | against | recall@1 | recall@5 | recall@10 | MRR | nDCG@10 | within 1,000 | within 2,000 | within 4,000 | cut at 1,000 | cut at 2,000 | cut at 4,000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `hybrid:bge-small-en-v1.5@default` | `hybrid:bge-small-en-v1.5@default+by-chunk` | **+12.0** [+8.2, +16.1], p < 0.001 | **+3.0** [+1.1, +5.2], p 0.0039 | +0.0 [+0.0, +0.0], p 1 | **+0.080** [+0.056, +0.106], p < 0.001 | **+0.041** [+0.022, +0.061], p < 0.001 | **-38.2** [-44.2, -32.6], p < 0.001 | **-15.4** [-19.9, -10.9], p < 0.001 | **-3.0** [-5.2, -1.1], p 0.0039 | - | - | - |
| `h6/hybrid:bge-small+article` | `default/hybrid:bge-small` | **+10.1** [+4.9, +15.0], p < 0.001 | **+4.5** [+2.2, +7.1], p < 0.001 | **+1.9** [+0.4, +3.8], p 0.031 | **+0.080** [+0.047, +0.113], p < 0.001 | **+0.048** [+0.022, +0.075], p < 0.001 | **-56.5** [-62.5, -50.6], p < 0.001 | **-33.7** [-39.7, -27.7], p < 0.001 | **-11.6** [-16.5, -7.1], p < 0.001 | **-35.2** [-41.2, -29.2], p < 0.001 | **-14.2** [-19.1, -9.7], p < 0.001 | -1.5 [-4.5, +1.5], p 0.33 |
| `hybrid:bge-small-en-v1.5@h6` | `h6/hybrid:bge-small+article` | +0.0 [-3.4, +3.4], p 1 | -1.1 [-3.0, +0.4], p 0.22 | -0.8 [-2.6, +1.1], p 0.45 | -0.005 [-0.027, +0.017], p 0.67 | -0.009 [-0.028, +0.009], p 0.36 | **+21.7** [+16.5, +27.0], p < 0.001 | **+24.3** [+19.1, +30.0], p < 0.001 | **+12.7** [+8.6, +17.2], p < 0.001 | - | - | - |
| `h6/hybrid:bge-small+article-hits` | `h6/hybrid:bge-small+article` | -1.1 [-2.6, +0.0], p 0.12 | -0.8 [-1.9, +0.0], p 0.25 | -0.8 [-1.9, +0.0], p 0.25 | -0.010 [-0.022, -0.001], p 0.12 | **-0.013** [-0.025, -0.004], p 0.015 | **+24.0** [+18.7, +29.2], p < 0.001 | **+26.2** [+21.0, +31.8], p < 0.001 | **+12.7** [+8.6, +17.2], p < 0.001 | **+18.7** [+13.9, +23.6], p < 0.001 | **+12.0** [+7.9, +16.1], p < 0.001 | **+2.6** [+0.4, +5.2], p 0.039 |
| `h6/hybrid:bge-small+context-embedded+article` | `h6/hybrid:bge-small+article` | -0.8 [-3.8, +2.2], p 0.65 | +0.4 [-1.1, +1.9], p 0.69 | -0.4 [-1.9, +1.1], p 0.69 | -0.006 [-0.025, +0.013], p 0.55 | -0.006 [-0.021, +0.009], p 0.45 | +0.0 [-3.4, +3.4], p 1 | +0.0 [-3.4, +3.8], p 1 | +1.5 [-1.1, +4.1], p 0.27 | -0.4 [-3.0, +2.6], p 0.8 | +0.4 [-2.6, +3.4], p 0.82 | -0.4 [-1.9, +1.1], p 0.69 |
| `h6/hybrid:bge-small+context-embedded+article-hits` | `h6/hybrid:bge-small+context-embedded+article` | -1.1 [-2.6, +0.0], p 0.12 | -1.1 [-2.6, +0.0], p 0.12 | -1.1 [-2.6, +0.0], p 0.12 | -0.011 [-0.023, -0.001], p 0.12 | **-0.014** [-0.026, -0.005], p 0.0076 | **+21.7** [+16.9, +26.6], p < 0.001 | **+24.7** [+19.5, +30.0], p < 0.001 | **+10.5** [+6.7, +14.6], p < 0.001 | **+16.1** [+11.2, +21.0], p < 0.001 | **+11.2** [+7.5, +15.4], p < 0.001 | +2.2 [+0.0, +4.9], p 0.065 |
| `default/hybrid:bge-base+context-embedded+article-hits` | `default/hybrid:bge-base` | **+12.0** [+6.7, +17.2], p < 0.001 | **+4.5** [+1.9, +7.5], p < 0.001 | -0.8 [-1.9, +0.0], p 0.25 | **+0.084** [+0.052, +0.117], p < 0.001 | **+0.038** [+0.012, +0.064], p 0.0036 | **-36.7** [-43.1, -30.7], p < 0.001 | **-13.9** [-18.7, -9.0], p < 0.001 | **-3.0** [-5.2, -0.8], p 0.012 | **-18.7** [-24.0, -13.5], p < 0.001 | **-6.0** [-9.7, -2.2], p 0.0023 | -0.8 [-2.2, +0.8], p 0.38 |

Taken from an earlier run: `bm25@default`, `hybrid:bge-base-en-v1.5@default`, `default/hybrid:bge-small`, `default/hybrid:bge-base`, `h6/hybrid:bge-small+article`, `hybrid:bge-small-en-v1.5@h6`, `h6/hybrid:bge-small+article-hits`, `h6/hybrid:bge-small+context-embedded+article`, `h6/hybrid:bge-small+context-embedded+article-hits`.
<!-- /bench -->
