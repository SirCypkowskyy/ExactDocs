# A weak best match after reranking

!!! abstract "TL;DR"
    - A reranked search says `weak_match: true` in `retrieval` when even its best candidate scored
      under a threshold measured for its reranker. The results are still returned.
    - Four rerankers have a threshold, each set on the golden set's tuning part so that 90% of the
      answerable questions clear it. On the held-out part they flag 71% to 100% of the
      unanswerable questions, and 5% to 13% of the answerable ones.
    - A reranker without a measured threshold, and a search that nothing reranked, say nothing:
      no `weak_match` field. BM25's score is not used.

| | |
|---|---|
| **Status** | Accepted, 2026-12-12 |
| **Scope** | `retrieval.weak_match` of `search_docs`, `view_search` and `GET .../search`; `WEAK_MATCH_BELOW` in `exactdocs.retrieval.constants._queries` |
| **Issue** | #747 (part of #729) |
| **Decided by** | The owner approved #747; the thresholds come from #743's recorded scores |

## Context

No search tells a caller that a version's docs do not answer its question. All 54 unanswerable
golden cases come back with results ([Known weak spots](../benchmark/defaults.md#known-weak-spots)).
#743 recorded every reranker's score for BM25's first 32 candidates of every golden question, and
found that a reranker's best score separates the answerable questions from the unanswerable ones
far better than BM25's: an area under the ROC curve of 0.93 and 0.92 for
`gte-reranker-modernbert-base` on the tuning and held-out parts, against 0.81 and 0.84 for BM25
([Rerankers, the query and result size](../benchmark/retrieval/variants.md)).

## Decision

**One threshold per reranker, set on the tuning part.** For each reranker, the highest threshold,
floored to two decimals, under which at most 10% of the tuning part's answerable questions fall.
`packages/exactdocs/evals/weak_match.py` computes it from the recorded scores, over each question's
first 32 BM25 candidates (what a search reranks by default). No model was called again.

| Reranker | Weak under | Tuning: unanswerable flagged | answerable flagged | Held-out: unanswerable flagged | answerable flagged |
|---|---:|---|---|---|---|
| `gte-reranker-modernbert-base` | 0.89 | 73.1% (19 of 26) | 9.7% (13 of 134) | 78.6% (22 of 28) | 12.8% (17 of 133) |
| `bge-reranker-v2-m3` | 0.46 | 69.2% (18 of 26) | 9.0% (12 of 134) | 75.0% (21 of 28) | 10.5% (14 of 133) |
| `jina-reranker-v3` | 0.32 | 84.6% (22 of 26) | 8.2% (11 of 134) | 71.4% (20 of 28) | 10.5% (14 of 133) |
| `claude-haiku-5.5` as the judge | 0.9 (a rating of 9) | 100% (26 of 26) | 3.7% (5 of 134) | 100% (28 of 28) | 5.3% (7 of 133) |

The held-out columns are the ones to quote: the thresholds were not chosen on them. With 28
unanswerable held-out questions, one question is 3.6 points.

**The signal is in `retrieval`.** `weak_match` sits next to the steps that ran, where #730 put how
the search ran ([the `retrieval` field](retrieval-report.md)). `true`: the best match is under the
threshold. `false`: it clears it. Absent: nothing is known. The results are returned either way: a
weak match is often still the closest the docs come, and 10% of answerable questions are flagged
by design.

**No signal without a measured threshold.** A reranker that is not in the table (MiniLM, the 8-bit
ModernBERT export, Cohere, a decision model, a search backend's own ranker) gives none, and neither
does a search nothing reranked. A guessed threshold would claim a precision nobody measured.

**Not MiniLM, not BM25.** `ms-marco-MiniLM-L-6-v2`'s best score separates no better than BM25's
(0.80 and 0.86 against 0.81 and 0.84), and at the same 10% it flags 50% of the held-out unanswerable
questions, as BM25 does. #747 asked that a search without a reranker not claim a signal BM25's score
cannot give, so neither gets one.

**A threshold is the model's, not the provider's.** The table is keyed by the model name without an
`org/` prefix, in lower case, with `.` read as `-` (`model_key`). So
`Alibaba-NLP/gte-reranker-modernbert-base` matches whether it runs in process, under TEI or behind
another endpoint, and the judge matches as OpenRouter (`anthropic/claude-haiku-5.5`) and as
Anthropic's API (`claude-haiku-5-5`) spell it. Another spelling, such as a Bedrock model ID, gets no
signal, which fails safe.

**One score scale for every cross-encoder.** The scores were recorded with sentence-transformers,
which gives a cross-encoder's sigmoid, from 0 to 1. TEI gives the same unless asked for raw scores,
which ExactDocs never asks. fastembed gives the logit, so the in-process adapter now returns its
sigmoid too, and the `Reranker` port says scores are in that scale. The order is unchanged, since
the sigmoid is monotonic, but an in-process reranked result's `score` is now 0 to 1 where it was a
logit. The judge's score is its rating over 10, so its threshold is 0.9.

## Consequences

- In-process reranked results show a `score` from 0 to 1 instead of the model's logit, as every
  other reranker's already did. Nothing in ExactDocs read the logit: hybrid fusion scales the BM25
  and vector halves before reranking, and the reranked order is the same.
- An agent can tell a search that probably missed from one that probably did not, when the library
  reranks with a measured model. The server instructions and the field's description say what it
  means. `view_search` adds `; weak match` to its line.
- The thresholds hold for the conditions they were measured in: BM25's candidates at the default
  chunking, the chunk text alone, a window of 1,024 tokens for the cross-encoders, 3,000 characters
  per candidate for the judge (a search sends it 2,000), and these five projects' docs. A hybrid
  search reranks other candidates, and TEI reads up to 8,192 tokens. A library that lowers its
  rerank top N, or a judge that fits fewer than 32 candidates in its call, takes the best of fewer
  candidates, which leans towards "weak". None of these was measured.
- `query-docs` reranks too but answers in text without a `retrieval` object, so it carries no
  signal.
- A new reranker gets a threshold only from recorded scores on the tuning part: record them with
  `variant_scores.py`, run `weak_match.py`, and add the line to `WEAK_MATCH_BELOW` and to the table
  above.
- On the agent benchmark the signal did not make agents refuse unanswerable questions more often.
  With `claude-haiku-5.5` as the judge it fired on 91% to 98% of the 54 unanswerable questions,
  and the agents shown it answered as many wrongly as the agents not shown it: `gpt-oss-120b` 23
  and 23 (p 1), `claude-haiku-5.5` 4 and 5 (p 0.75). They got the served text's `; weak match`
  without the server's instructions
  ([The weak-match signal](../benchmark/agent/result-shapes.md#the-weak-match-signal-747)).
