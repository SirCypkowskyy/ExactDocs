# Weak matches

!!! abstract "TL;DR"
    - A reranked search says `weak_match: true` in its `retrieval` when even its best result
      scored under the threshold measured for the reranker: the version's docs may not answer
      the query. The results are still returned.
    - Four rerankers have a threshold: `gte-reranker-modernbert-base`, `bge-reranker-v2-m3`,
      `jina-reranker-v3` and `claude-haiku-5.5` as the judge.
    - Any other reranker, and a search nothing reranked, has no `weak_match` field. A search nothing
      reranked names the query words its results miss instead (`missing_words`).

No search comes back empty for a question its version does not answer: there is always a closest
chunk. A reranker's score of that closest chunk tells the two apart far better than BM25's score
does ([Rerankers, the query and result size](../benchmark/retrieval/variants.md)), so a search
that a measured reranker reordered says how its best match scored:

```json
{
  "mode": "bm25",
  "source": "default",
  "steps": [{"step": "full_text"}, {"step": "rerank", "model": "Alibaba-NLP/gte-reranker-modernbert-base"}],
  "weak_match": true
}
```

- `true`: the best score is under the reranker's threshold. Check the results before relying on
  them, or say the docs do not cover it.
- `false`: the best score clears it.
- absent: nothing reranked, or the reranker has no measured threshold. Nothing is known.

`view_search` ends its line with `; weak match` when it is true. The REST search
(`GET .../search`) carries the same field. `query-docs` answers in text and has no `retrieval`, so
it does not carry it.

## Without a reranker

A search nothing reranked, or one that shows no result its reranker read, gives facts instead of a
verdict:

- `missing_words`: words of the query that none of the results holds, common English words aside.
  Words are compared without case and common English endings, and `retryPolicy` is held by a text
  that says `retry policy`. Words in scripts written without spaces between words (Chinese,
  Japanese, Thai) or with particles joined to them (Korean) are never named. Absent when the results
  hold every word.
- `related_libraries`: other libraries imported from the same repository, which may hold what this
  one does not. Named when nothing matched, words are missing or `weak_match` is true, and only
  those the caller may read.
- When the version is not embedded yet, the text of `search_docs` says that full-text search
  answered alone and may miss passages worded differently (`fallback_reason` is
  `embedding_in_progress`).

There is no threshold on the share of words held. On the golden set's held-out part, one that keeps
90% of the tuning part's answerable questions flags 32% of the unanswerable questions and 12% of
the answerable ones; with rare words weighted more, 54% and 10%. That is no better than BM25's
score, which gives no signal either ([decision](../decisions/weak-match.md)).

## The thresholds

Each was set on the golden set's tuning part so that 90% of the answerable questions clear it, and
tested on the held-out part: [the thresholds and their rates](../decisions/weak-match.md#decision).
On the held-out part they flag 71% to 100% of the unanswerable questions and 5% to 13% of the
answerable ones.

A threshold belongs to the model, whether it runs in process, under TEI or behind an endpoint. The
model name is matched without its `org/` prefix, in any letter case and with `.` read as `-` (the
judge as `claude-haiku-5.5` or `claude-haiku-5-5`); a name spelled otherwise, such as a Bedrock
model ID, gets no signal. Every cross-encoder's score is from 0 to 1, in process too. The 8-bit
ModernBERT export, MiniLM (which separates no better than BM25), Cohere's models and decision models
have none.
