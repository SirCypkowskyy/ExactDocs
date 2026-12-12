# Identifier parts and prefixes in the full-text index

!!! abstract "TL;DR"
    - SQLite's full-text index now ranks by the heading, path and text split into identifier
      parts (`retryPolicy` as `retrypolicy retry policy`, `.strict()` as `strict`). The text as
      written stays beside them, for snippets and quoted phrases.
    - A query word of four characters or more also matches as the start of a longer word:
      `tokenizer` finds `tokenizers`, `safeParse` finds `safeParseAsync`.
    - On the golden set's held-out part BM25 puts the answer first for 78.2% of questions against
      69.9% (+8.3 points, p 0.012), and no metric is significantly worse.
    - The index is rebuilt by an Alembic revision when the server starts. Nothing is fetched or
      imported again and no command is needed. The libSQL backend gets the same columns and
      matching, and rebuilds its table from its own rows when it opens. PostgreSQL's index does
      not change.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | `retrieval_search` (FTS5) and its revision `9c3e5a7f1d24`, `FORMAT` 3, `FTS_COLUMNS` and `PREFIX_MIN` in the retrieval constants, `fts_row` and `fts_match` in the SQLite adapter, and libSQL's `<prefix>_search`, which is built from them |
| **Issue** | #732 |
| **Decided by** | The owner's rule for choices in E16: the best retrieval quality that does not make ExactDocs harder to set up. A reindex is acceptable when it runs by itself |

## Context

The [failure reading](../benchmark/retrieval/failures.md) found questions that miss because the
index cuts an identifier another way than the question writes it (`.safeParse()` is indexed as
`.safeparse`, a word before a full stop keeps the stop). An identifier's parts were only in the
identifiers column, weighed at a tenth of the text. #743 measured a cleaner tokenizer and a
heavier identifiers column; neither was confirmed. This round measured what #743 left out: a
proximity boost, prefix matches, and identifiers split in every column
([Rerankers, the query and result size](../benchmark/retrieval/variants.md#the-query-and-the-index-732)).

## Decision

**Split columns beside the text as written.** The table gains `heading_words`, `path_words` and
`text_words`: the heading, path and text as `identifier_tokens` writes them, each word whole
(without a leading dot or trailing stop) and then its parts. BM25 weighs them as the heading, path
and text were weighed (20, 4 and 1), the identifiers column stays at 0.1, and the three columns as
written weigh nothing. They remain because the snippet is cut from the text as written and a
quoted phrase must match words next to each other, which the parts would separate.

**Prefix matches.** Every query term of `PREFIX_MIN` (4) characters or more is matched whole and
as a prefix (`"term" *`). A term that matches whole counts twice. Shorter terms would match too
much (`tok`, `api`).

**Automatic.** FTS5 tables cannot gain a column, so the revision rebuilds the table on start as
a91c4e7b3d02 did and records format 3. `exactdocs reindex` builds the same table.

### The measurement

`just retrieval-variants --offline --part tuning` chose, `--part held-out` decided; against BM25
as it was (McNemar mid-p for recall, a permutation test for MRR and nDCG@10).

| Held-out part, 133 answerable questions | recall@1 | recall@5 | MRR | nDCG@10 | recall in 1,000 tokens |
|---|---|---|---|---|---|
| BM25 before | 69.9% | 93.2% | 0.798 | 0.752 | 41.4% |
| **prefixes and split columns (now)** | **78.2%** (+8.3, 15 gained, 4 lost, p 0.012) | 94.0% (p 0.73) | **0.852** (p 0.004) | **0.792** (p 0.003) | 45.9% (p 0.14) |

On the tuning part (134): recall@1 73.9% against 71.6% (p 0.45), recall@5 94.8% against 89.6%
(7 gained, none lost, p 0.008), MRR 0.831 against 0.793 (p 0.053), nDCG@10 0.804 against 0.762
(p 0.004). Recall within 2,000 and 4,000 tokens is 2.3 and 1.5 points lower on the held-out part,
neither significant.

Under hybrid search on bge-small with convex fusion, the new BM25 half lifts rank 1 from 79.0% to
82.0% (p 0.12), MRR by 0.025 (p 0.03) and nDCG@10 by 0.019 (p 0.04), head to head in a side run.
The app's own retrieval bench (`just retrieval-bench --offline --configs bm25 --part held-out`)
gives every held-out question the rank the eval's `prefix-all+split-beside` gives it.

The candidates were fixed on the tuning part before the held-out part was asked: the proximity
boost at its best setting, prefixes alone, split tokens alone, and prefixes with split tokens and
the identifiers column at 0. That combination won (+9.0 points, p 0.004, which also passes a
Bonferroni bound of 0.007 for the seven variants asked of the held-out part in that run). Two forms of it were then
measured on both parts because the shipped index has constraints the eval had not: keeping the
identifiers column at 0.1 (one question fewer at rank 1) and keeping the text as written beside the
split columns (the same ranks within one question). The shipped form is that last one; its own
p 0.012 is a check on a known winner, not a test chosen in advance.

## Considered options

- **Split tokens in place of the text.** Rejected: snippets would show the split tokens, and a
  quoted phrase would no longer match across an identifier.
- **Only the identifiers column, heavier, with prefixes** (no reindex). +8.3 points at rank 1 on
  the held-out part too, but recall within 4,000 tokens fell 4.5 points (p 0.09) and within 1,000
  tokens on the tuning part 4.5. The identifiers column's weight also sets PostgreSQL's.
- **Only what the text lacks in the identifiers column** (each word's clean form and parts, no
  repeats). Tuned on the tuning part at 0.1 to 2: at best +0.8 points at rank 1, and recall within
  1,000 tokens 6.7 points lower (p 0.03). Not taken to the held-out part.
- **A proximity boost** (neighbouring words of the question as phrases or within `NEAR` 3 or 10,
  at 1, 0.5 or 0.25 of the terms' weight). Every setting lost rank 1 on the tuning part or stayed
  level; the best one gained 2.3 points held out (p 0.34). Not adopted.
- **Prefixes alone.** +4.5 points held out (p 0.12): not a win.
- **Dropping the identifiers column** in this rebuild, since the split columns hold its words
  too (`prefix-all+split-beside+identifiers-0`). Against the shipped form it lost a little on both
  parts and gained nothing: tuning recall@1 73.1% against 73.9% (p 0.5) and MRR 0.827 against
  0.831; held-out recall@1 level, recall@5 92.5% against 94.0% (p 0.25) and MRR 0.850 against
  0.852. Kept, at 0.1.

## Consequences

- The FTS5 index holds the text three times: as written, split, and in the identifiers column.
  Its size grows by about the text's share (heading and path are short).
- A search runs a little longer: in the recorded eval run, p50 rose from 3.5 ms to 6.1 ms and
  p95 from 5.9 ms to 11.7 ms on the golden corpus, from the prefix lookups. FTS5 has no prefix index here; one would need its own measurement.
- `count_many` counts prefix matches too, so a search's total can grow.
- Highlights are computed from the query's words, so a word matched only as a prefix
  (`tokenizers` for `tokenizer`) is not highlighted.
- Scores change scale. They only compare within one search.
- libSQL's search backend is the same FTS5 index on a server or a file. Its table, rows, weights
  and match come from `FTS_COLUMNS`, `fts_row` and `fts_match`, the ones SQLite's index uses, so
  it ranks the same. A table an older build made is rebuilt from its own rows (the heading, path
  and text every format keeps) when the backend opens, with no command.
- PostgreSQL (full-text search and `pg_search`), DuckDB and the other external indexes keep their
  own tokenization and were not measured.
- The eval's plain `bm25` variant stays the search before this change, so the recorded tables keep
  their baseline; `prefix-all+split-beside` is the search shipped now, and a test holds it to the
  app's own ranks.
