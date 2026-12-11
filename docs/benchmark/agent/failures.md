# Why the wrong answers are wrong

!!! abstract "TL;DR"
    - Every `exactdocs` answer the judge did not count in the recorded run was read with its
      tool calls (#733): 36 of `gpt-oss:120b`'s 60 and 10 of `kimi-k3`'s.
    - In 32 of the 46 the answer is right for the question as asked. It is short of a fact the
      case lists and the question does not ask for: a default, a caveat, a related option.
    - The search never missed: in no case was a section the question asks for absent from what
      the agent's searches returned.
    - What the tools could have changed: 10 of `gpt-oss:120b`'s 36 misses and 1 of `kimi-k3`'s 10.
      Six are unanswerable questions answered anyway, three were answered from snippets
      without reading, one from a page read, one stopped on a refused version name.
    - The judge was wrong twice. Once it called text that is in the pinned documentation an
      invention, because it sees the reference and not the documentation.
    - So on these 60 questions accuracy can hardly move with the tools' shape. Tool calls and
      tokens can ([Result shapes](result-shapes.md)).
    - Judged again on the facts each question asks for, with the answering sections' text (#749):
      29 of the 46 now count, 26 of the 32 the golden case asked too much of and both of the
      judge's errors. `gpt-oss:120b` misses 14 of 60 and `kimi-k3` 3.

The run is the recorded one ([Runs](runs.md)): 60 questions, two agent models, `exactdocs` with
BM25, judged by `glm-5.3`. Each case is in [Every wrong answer](failure-cases.md).

## How the answers were read

- The report keeps each question's tool calls (name, arguments cut at 200 characters, error),
  the chunks and articles read in full, the answer and the judge's reason. It did not keep
  what a tool returned, nor its size; it does from #733 on (`result_chars`).
- To see what the agent was handed, every recorded call was made again on the same pinned
  corpus, with ExactDocs at `bfd8ccb55728`. The run was at `345de89ced05`: a result may differ
  where the ranking changed since (quoted phrases, #705).
- `view_article` counts as a read here: the model got the article's text from it. The report's
  *Read the answer* does not count it.
- The reader was a model (Claude), not a person. The table of cases gives one line per answer
  so each call can be checked.

## One cause per answer

The first rule that applies, in this order:

1. no answer: what ended the run;
2. the answer states every fact: the judge;
3. every fact it lacks is one the question does not ask for (a default, a caveat, a related
   API, a history): the golden case asks more than the question;
4. otherwise, by what the agent had of the missing fact's section: never returned by a search
   (the search missed), returned and not read, or read.

| Cause | `gpt-oss:120b` | `kimi-k3` |
|---|---|---|
| The golden case asks more than the question | 24 | 8 |
| The golden case is ambiguous (the pinned docs say two things) | 1 | 0 |
| Answered a question the version's docs do not cover | 5 | 1 |
| The search found it, the agent did not read it | 3 | 0 |
| The agent read it and still left a fact out | 1 | 0 |
| Tool error (a version name the server refused) | 1 | 0 |
| The judge is wrong | 1 | 1 |
| The search missed | 0 | 0 |
| Stopped early or hit the request limit | 0 | 0 |
| Wrong version, as the first cause | 0 | 0 |
| **Not counted by the judge** | **36** | **10** |

Two answers were flagged wrong for the version. Both have another first cause: one was answered
from snippets, one is an unanswerable question answered anyway.

### The golden case asks more than the question

`correct` needs every fact a case lists, and the agent is told to answer briefly.

| Question | The fact the answer lacked |
|---|---|
| What status does a client get when its upload is over the `RequestBodyLimitMiddleware` limit? | the limit is set with `max_body_size`; multipart data counts toward it |
| Which function parses env-style strings like "yes", "off" or "enabled" into booleans? | unknown strings fail with `invalid_value`; the lists can be customized |
| What stdio settings and process name options does `utilityProcess.fork` take? | `fork` can only be called after the app is ready |

What the agent had of the missing fact's section, over these 32 answers:

| | `gpt-oss:120b` | `kimi-k3` |
|---|---|---|
| Read in full | 17 | 4 |
| In the search results, not read | 5 | 2 |
| Never returned by its searches | 2 | 2 |

- In 21 of 32 the agent had read the section and left the fact out, so more text in the
  result would not have changed the grade.
- The four "never returned" are cross-page and version-change cases whose second section holds
  only the unasked fact (a security checklist, a release note); the agent never searched for
  it.
- With these, the ambiguous case and the judge's two errors counted as right, `gpt-oss:120b`
  answers 50 of 60 and `kimi-k3` 59 of 60. That is a reading, not a judged number; judged
  again, it is 46 and 57 ([below](#judged-again-749)).

### Answered a question the docs do not cover

Six of the eleven misses the tools could have changed. The pattern is the same in four:

- a search for the subject's own word returns nothing (`Bun`, `msgpack`, `103`, `encode(`), or
  results that do not contain it (`MessagePack`: ten results, none about it);
- the agent searches on with looser words, reads a neighbouring page and answers from it or
  from memory. `gpt-oss:120b` searched 15 times for Zod's `.encode()`, four of them returning
  nothing, spent 523,586 input tokens and invented the method.

An empty result is `"results": []` among the other fields. Nothing says "this version does not
cover it", and a result that matches other words of the query looks like any other.

### Found, not read

`gpt-oss:120b` answered three questions from the snippets of one or two searches. The section
was among the first five results each time. A snippet is about 140 characters:

- it dated a deprecation to v38 because the snippet named the methods and not the release (32);
- it imported Zod 3 and Zod 4 from `zod`, where the section it did not open gives the subpaths.

It answered 8 of its 60 questions without reading anything and got 2 right; `kimi-k3` did so
once.

### The judge

- `kimi-k3` stated all four facts on Electron's `--ignore-scripts` and was graded `wrong` for
  inventing `npx install-electron --no` and `ELECTRON_INSTALL_PLATFORM`. Both are in the pinned
  v45.3.2 documentation (`docs/breaking-changes.md`, `docs/tutorial/installation.md`). The judge
  reads the reference, never the documentation, so a fuller quote than the reference can look
  invented.
- `gpt-oss:120b` wrote that a per-parse error map "no longer overrides" the schema's; the judge
  wanted "in Zod 3 it won" said outright.

More on the judge: [The judge, checked](judge.md).

## Against Grounded Docs, question by question

| | `gpt-oss:120b` | `kimi-k3` |
|---|---|---|
| Grounded Docs right, ExactDocs not | 7 | 5 |
| ExactDocs right, Grounded Docs not | 4 | 6 |
| Answered without reading a page or chunk, ExactDocs | 8 of 60 | 1 of 60 |
| Answered without reading a page, Grounded Docs | 39 of 60 | 42 of 60 |

- The swaps go both ways and are mostly the same kind as above: one answer happened to
  include the unasked fact and the other did not.
- What differs is how the answer was reached. With Grounded Docs the agents answered two
  questions in three from `search_docs` alone, because each result is the matching passage with
  the text around it. With ExactDocs a search returns pointers, so nearly every answer costs a
  read.
- In 9 of the 12 questions Grounded Docs won, its agent used fewer input tokens: mostly 5,000
  to 19,000, against 17,000 to 37,000 with ExactDocs.
- Grounded Docs' result was not recorded either, so "what its tool returned that ours did not"
  is read from its calls, not from its text: one search, no read, and the fact in the answer.

## Judged again (#749)

Each golden case now lists the facts its question asks for apart from the others
([the rule](../../evals/golden-set.md#asked-and-extra-facts)), and the judge grades `correct` on
the asked ones with the answering sections' text in front of it
([The judge](../../evals/agent-bench.md#the-judge)). The same 46 answers, graded again by
`glm-5.3` on 2026-12-11:

| Cause above | Answers | Now `correct` | `partially_correct` | `wrong` | No answer |
|---|---|---|---|---|---|
| The golden case asks more than the question | 32 | 26 | 3 | 3 | |
| The golden case is ambiguous | 1 | 1 | | | |
| The judge is wrong | 2 | 2 | | | |
| Answered a question the docs do not cover | 6 | | | 6 | |
| Found, not read | 3 | | 3 | | |
| Read it and still left a fact out | 1 | | 1 | | |
| Tool error | 1 | | | | 1 |

- Both of the judge's errors are fixed. The `--ignore-scripts` answer is `correct`: the judge
  reads `npx install-electron --no` in the section's text and states it as an extra fact.
- Three of the 32 stay short of a fact the rule counts as asked: `webviewTag: true` for a
  question that names the webview tag, and the release that added `httpx2` to a question that
  asks what TestClient needs *now* (twice). #733's reading counted these facts as unasked.
- Three of the 32 are now `wrong`. In two, the judge, with the documentation in hand, found a
  detail the answer added that the docs do not have: a mypy check of `frozen` in Pydantic 1.10,
  a close code of 0 for a WebSocket. In the third, an `app.getPath` answer listed the names and
  stated none of the asked facts about `userData` and `sessionData`.
- The rest is what the tools can change: the 6 answers to questions the version does not cover,
  the 3 answered from snippets, the tool error and the incomplete read. That is 10 of
  `gpt-oss:120b`'s 14 misses and 1 of `kimi-k3`'s 3.

## What follows

- **For the benchmark:** done in #749. `correct` counts the facts the question asks for, and
  completeness reports the others.
- **For the tools:** say when a search found nothing good, and put the answering text in the
  search result. Both are measured as eval-only shapes on [Result shapes](result-shapes.md).
- **Not found here:** a retrieval miss, a wrong-version read, a request limit. `kimi-k3` once
  searched without `ref` and got the default version, which happened to be the right one.
