# What each agent run found

!!! abstract "TL;DR"
    - First run (2026-11-24): with ExactDocs, accuracy rose from 13.3% to 43.3% for `gpt-oss:120b`
      and from 33.3% to 85.0% for `kimi-k3` (McNemar p = 2.1e-05 and 4.7e-10), and no answer was
      true of another version only.
    - Grounded Docs (2026-11-25): 45.0% and 81.7%, as accurate as ExactDocs on these 60 questions,
      with fewer tool calls (about 3.5 a question against 5.5).
    - #573's tools that take loose arguments removed `gpt-oss:120b`'s tool errors. Accuracy did not
      change (5 questions gained, 6 lost, p = 0.77).
    - #575 then grouped search results by article, and #588 gave the model `read_article`'s text.
    - A local model on 120 held-out questions (#495, 2026-12-22): 15.8% without documentation,
      80.0% with ExactDocs, 65.0% with Grounded Docs. The gain over no documentation holds up. The
      gap between the two tools is unclear, because the judge marked down right answers for saying
      more than it could check: [below](#a-local-model-on-120-held-out-questions-495-2026-12-22).
    - Every other number on this page is as the run's own judge gave it, on the old rubric: `correct`
      needed every listed fact. The recorded run was judged again on 2026-12-11 on the facts each
      question asks for (#749); its numbers are on [Every table](results.md).

The recorded run, its settings and how it went are on [Runs](runs.md#the-run); the newest
numbers are on [Every table](results.md).

## The first run (2026-11-24)


| | |
|---|---|
| Agent models | `gpt-oss:120b` (OpenAI)[^cutoff] and `kimi-k3` (Moonshot AI), from different vendors |
| Judge | `glm-5.3` (Z.ai) |
| Questions | 60 golden questions (2 of each kind in each project, a seeded stratified sample) |
| Answers | 240 |

[^cutoff]: Its model card gives a June 2024 knowledge cutoff, before the newest pinned version of
    every project.

With the ExactDocs tools (both models' answers were asked again on 2026-11-25, see *Tools that
take loose arguments* and *Search results grouped by article* below; the tables on [Every table](results.md) hold
the newest):

- **Accuracy rose for both models, significantly.**

    | Model | `none` | `exactdocs` | Difference | Gained / lost | McNemar p |
    |---|---|---|---|---|---|
    | `gpt-oss:120b` | 13.3% [5.0, 21.7] | 43.3% [31.7, 56.7] | +30.0 points [+18.3, +43.3] | 19 / 1 | 2.1e-05 |
    | `kimi-k3` | 33.3% [21.7, 45.0] | 85.0% [75.0, 93.3] | +51.7 points [+40.0, +65.0] | 31 / 0 | 4.7e-10 |

- **No answer was true of another version only.** Without documentation the judge flagged 15 of
  `gpt-oss:120b`'s 60 answers (25%) and 5 of `kimi-k3`'s (8%) as stating what holds for another
  version; with ExactDocs, none of either model's.
- **More right refusals.** On the 10 `unanswerable` questions, `kimi-k3` said the documentation
  does not cover it 9 times with ExactDocs against 2 without; `gpt-oss:120b` 4 against 2. Neither
  model refused an answerable question with ExactDocs.
- **What it costs depends on the model.**
    - `gpt-oss:120b` took twice as long (2.9 s to 6.0 s a question on average, p95 5.1 s to
      10.3 s; +3.1 s [+2.4, +3.7], p = 0.0001) and wrote 21% more output tokens (745 to 901,
      thinking included; p = 0.002).
    - `kimi-k3` was not slower: its mean fell from 19.1 s to 14.6 s and its output from 1,913 to
      1,318 tokens, neither significant (p = 0.19 and 0.073). Without documentation it thinks at
      length about versions it does not know (p95: 56 s and an estimated 5,400 thinking tokens);
      with it, the median rose (9.8 s to 12.5 s) and the long tail shrank (p95 33 s).
    - Both made about 5.5 tool calls a question. What the tools returned grew the input from
      about 200 tokens to 38,000 (`kimi-k3`) and 50,000 (`gpt-oss:120b`) a question: the bulk of
      the cost on a per-token price.
- **The judge is strict.** `correct` needs every fact the case lists, and the facts often go
  beyond the literal question; a brief, right answer is often `partially_correct` (24 of
  `gpt-oss:120b`'s 60 answers with ExactDocs). That lowers the accuracy of both arms alike.

## Grounded Docs (2026-11-25)

The same 60 questions and the same two agents and judge, added to
the run with `--resume` (120 answers; Grounded Docs 3.4.1 with full-text search, its default with
no model, as ExactDocs ran with BM25). With Grounded Docs' tools:

- **As accurate as ExactDocs on these 60 questions; far above no documentation.**

    | Model | `grounded-docs` | Against `none` | Against `exactdocs` | Gained / lost against `exactdocs` |
    |---|---|---|---|---|
    | `gpt-oss:120b` | 45.0% [31.7, 56.7] | +31.7 points, p = 1.9e-06 | +3.3 points [-8.3, +15.0], p = 0.58[^first-exactdocs] | 7 / 5 |
    | `kimi-k3` | 81.7% [71.7, 91.7] | +48.3 points, p = 1.9e-09 | -3.3 points [-13.3, +5.0], p = 0.51 | 3 / 5 |

    Neither difference between the two tools is significant, and their intervals span several
    points either way: 60 questions cannot tell them apart.

    [^first-exactdocs]: Against the ExactDocs answers asked again in #573's run. Against the
        first run's: +1.7 points [-8.3, +11.7], p = 0.75, 5 / 4.

- **Two answers wrong for the version.** The judge flagged 2 of `gpt-oss:120b`'s 60 answers, against
  none with ExactDocs in the first run (one in #573's); `kimi-k3` had none.
    - One put a deprecation in the wrong Electron release; one cited later Pydantic docs while
      rightly saying v2.5.3 does not cover the question.
    - The agents sometimes searched Grounded Docs with an X-range (`4.36.x`, `5.x`: 22 of its 238
      searches), which can match a newer indexed version of the range than the one asked;
      ExactDocs takes one exact version.
- **Right refusals on `unanswerable` questions:** `kimi-k3` 7 of 10 (9 with ExactDocs),
  `gpt-oss:120b` 5 of 10 (4 with ExactDocs); no answerable question refused.
- **Fewer calls and tokens.**
    - About 3.5 tool calls a question, against 5.5 with ExactDocs (4.7 for `gpt-oss:120b` in
      #573's run).
    - Output tokens 24% lower for `kimi-k3` (-310, p = 0.0001). For `gpt-oss:120b`, 7% lower
      against #573's ExactDocs answers, not significant (-56 [-144, +47], p = 0.25); 13% against
      the first run's (-117 [-198, -31], p = 0.0097).
    - Input tokens: 16,065 a question for `kimi-k3` against 37,754 (p = 0.0001); 41,413 for
      `gpt-oss:120b` against 43,023 (not significant; its p95, 177,000, is a few questions it
      searched 10 to 16 times, each answer a list of passages, before answering or reaching the
      request limit).
    - Each `search_docs` result carries the matching passage with the context Grounded Docs
      assembles around it, so the agents read fewer pages.
- **Wall time is not compared.** The `grounded-docs` answers ran a day after the first run, on a
  different day of Ollama Cloud: their 4.2 s and 8.4 s a question (6.0 s and 14.6 s with ExactDocs
  then; 5.3 s for `gpt-oss:120b`'s ExactDocs answers of #573's run, five hours after them) mix the
  tool with the provider's load. The time columns below are given, not read.
- *Read the answer* (8% and 10%) counts only whole pages read with `read_page` (22 of the 120
  answers); most answers came from `search_docs` passages, which do not count, as ExactDocs'
  snippets do not. It is not comparable with ExactDocs' 36% and 52%.

## Tools that take loose arguments (#573, 2026-11-25)

In the first run, `gpt-oss:120b` hit a tool
error in 21 of its 60 ExactDocs runs, 20 of them on an argument the tools refused (an empty
`query` of `resolve-library-id` 17 times, `path_prefix` on `search_docs` 4 times, `limit: 1000`,
a library's name instead of its ID). The harness ends a run whose tool fails twice, and both of its
`no_answer` runs ended that way. #573 made the tools take those arguments: an empty optional one
counts as not given, a number out of range is clamped, a name is resolved to its ID, `search_docs`
takes `path_prefix`, and a missing path names the closest ones. Its 60 ExactDocs answers were then
asked again, everything else kept (`--resume` on the other 300):

| `gpt-oss:120b`, `exactdocs` | First run | #573's run |
|---|---|---|
| Accuracy | 43.3% [31.7, 56.7] | 41.7% [30.0, 53.3] |
| Against `none` | +30.0 points [+18.3, +43.3], p = 2.1e-05 | +28.3 points [+16.7, +40.0], p = 4.0e-05 |
| `grounded-docs` against it | +1.7 points [-8.3, +11.7], p = 0.75 | +3.3 points [-8.3, +15.0], p = 0.58 |
| No answer | 2 | 1 |
| Runs with a tool error (calls) | 21 (26) | 1 (2) |
| Tool calls a question | 5.5 [4.8, 6.2] | 4.7 [4.2, 5.3] |
| Input tokens a question | 50,433 [41,271, 60,654] | 43,023 [34,322, 54,096] |
| Output tokens a question | 901 [806, 1,008] | 839 [752, 940] |
| Wrong for the version | 0 | 1 |

- **The errors are gone, the accuracy is not up.** 51 of the 60 runs sent `resolve-library-id` an
  empty `query` and all 60 sent `search_docs` an empty `path_prefix` (it is in the schema now);
  each would have failed before. Against the first run's answers, 5 questions were gained and 6
  lost (McNemar p = 0.77): what changed is the sampling of a model at medium thinking, not the
  tools. Of the 21 questions whose first run hit an error, 8 are right now, against 6.
- **The one error left is a path that does not exist.** On "How do I create a model from an ORM
  object?" (Pydantic v1.10.22) it asked `read_article` for `tmp_examples/models_orm_mode.md`. The
  error named `docs/usage/models.md` first, but it tried `docs/tmp_examples/models_orm_mode.md`
  next, and that second miss ended the run (`no_answer`), as in the first run.
- **One answer wrong for the version.** On "Which HTTP client library does TestClient need now?"
  (Starlette 1.10.0) it answered `httpx` after one search, without reading a section; the version
  uses `httpx2`.
- **`read_article` still gave it no text.** Its structured content holds the article's metadata,
  and pydantic-ai, which runs the agents, hands the model the structured content instead of the
  text (#587, fixed in #588). This run measures #573 alone; the next one will have both.

## Search results grouped by article (#575, 2026-11-25)

`search_docs` now returns its results
grouped by article, the best article first ([Retrieval results](../retrieval/grouping.md)),
and `read_article` hands the model its text (#588). Both models' 60 `exactdocs` answers were asked
again, the other 240 kept (`--resume`):

| | `gpt-oss:120b` before | after | `kimi-k3` before | after |
|---|---|---|---|---|
| Accuracy | 41.7% [30.0, 53.3] | 40.0% [28.3, 51.7] | 85.0% [75.0, 93.3] | 83.3% [73.3, 91.7] |
| After against before | | -1.7 points [-13.3, +8.3], 5 / 6, p = 0.77 | | -1.7 points [-11.7, +8.3], 4 / 5, p = 0.75 |
| Against `none` | +28.3 points, p = 4.0e-05 | +26.7 points [+15.0, +40.0], p = 7.6e-05 | +51.7 points, p = 4.7e-10 | +50.0 points [+38.3, +63.3], p = 9.3e-10 |
| `grounded-docs` against it | +3.3 points, p = 0.58 | +5.0 points [-5.0, +16.7], p = 0.39 | -3.3 points, p = 0.51 | -1.7 points [-11.7, +8.3], p = 0.77 |
| Wrong for the version | 1 | 2 | 0 | 0 |
| Runs with a tool error (calls) | 1 (2) | 1 (2) | 2 (2) | 1 (1) |
| Tool calls a question | 4.7 [4.2, 5.3] | 4.0 [3.5, 4.7] | 5.5 [4.8, 6.4] | 4.5 [4.0, 5.0] |
| Input tokens a question | 43,023 [34,322, 54,096] | 50,381 [34,420, 72,490] | 37,754 [28,714, 49,149] | 33,107 [28,356, 38,938] |
| Output tokens a question | 839 [752, 940] | 824 [726, 945] | 1,318 [1,138, 1,522] | 1,186 [1,049, 1,346] |

*Before* is the recorded run before this one: `gpt-oss:120b`'s answers of #573's run, `kimi-k3`'s of
the first run. Gained / lost and p: McNemar's test on the same 60 questions.

- **Accuracy did not change measurably.** Each model lost one question net (5 gained and 6 lost,
  4 and 5), the sampling of a model at medium thinking, as in #573's re-run; 60 questions cannot
  show a change this small either way. ExactDocs stays far above no documentation and level with
  Grounded Docs.
- **Fewer tool calls, significantly.** `gpt-oss:120b` -0.67 a question [-1.23, -0.12] (p = 0.022),
  `kimi-k3` -1.05 [-1.70, -0.47] (p = 0.0005), by a paired permutation test.
    - `kimi-k3` read 38 fewer chunks with `read_chunk` (72 against 110) and searched 10 fewer
      times (104 against 114).
    - `gpt-oss:120b` opened 17 fewer articles with `view_article` (27 against 44), whose text it
      read when `read_article` gave it none, and called `read_chunk` no more (9 before).
    - Grounded Docs still takes fewer: 3.6 and 3.45 a question.
- **Tokens.** `kimi-k3` wrote 132 fewer output tokens a question [-234, -36] (10%, p = 0.012); its
  input fell by 4,648, not significantly (p = 0.25). `gpt-oss:120b`'s output did not change
  (p = 0.65), and its input rose by 7,358, not significantly (p = 0.37; its p95, 143,000, is a few
  questions it searched or read at length).
- **Two answers wrong for the version, both `gpt-oss:120b`'s.** One put Electron's
  navigation-history deprecation in v38 instead of v32. One answered how to `.encode()` a Zod
  v4.0.17 schema, which that version cannot do (codecs came in 4.1): an `unanswerable` case.
  `kimi-k3` had none.
- **The one tool error left for `gpt-oss:120b` is a version's name.** On a Starlette 1.10.0
  question it called `search_docs` with `ref` `v1.10.0` twice. ExactDocs names that version
  `1.10.0`, and the error ("no index for /encode/starlette@v1.10.0") did not list the versions it
  has, so the second miss ended the run (`no_answer`). `kimi-k3`'s one error was an article path
  that does not exist; the error named the closest paths and it answered right.
- **More than the grouping changed.** #575's grouping and #588's `read_article` text both reached
  these answers, and `kimi-k3`'s answers before were the first run's, so #573's tools are new to
  it as well. This run cannot tell their effects apart.
- **Wall time is not compared**: these answers ran on another evening of Ollama Cloud.

## A local model on 120 held-out questions (#495, 2026-12-22)

A third agent model, `qwen4-35b-a3b` on the owner's own server, answered twice as many questions
as the runs above. It also judged them. No paid model was called.

- **Questions:** 120, 4 per kind and project, seed 495, from the golden set's
  [held-out part](../golden-set.md#tuning-and-held-out-parts), on which no ExactDocs setting was
  chosen. 23 of them are among the 60 above.
- **Arms:** `none`, `exactdocs` and `grounded-docs` (3.4.1, full-text). ExactDocs ran in two forms.
  `bm25` hands the model JSON, as in the runs above. `served` hands it the text the server sends
  other clients ([the shipped search text](result-shapes.md#the-shipped-search-text-748)).
- **Fixed before the first answer:** the sample, the limits, the tests and `bm25` as the main form
  ([the plan](https://github.com/SirCypkowskyy/ExactDocs/issues/495#issuecomment-7967281152)). The
  choice of `bm25` was not blind: in #734 this model had 45 of 60 right with it and 39 with
  `served`.
- ExactDocs ran at `a8c39974`. No answer was lost to a provider error.

| Arm | Accuracy | Wrong for the version | Right refusals (of 20) | Tool calls | Time (s) | Input tokens | Output tokens | Thinking tokens, in the output |
|---|---|---|---|---|---|---|---|---|
| `none` | 19 of 120, 15.8% [9.2, 22.5] | 16, 13.3% [7.5, 20.0] | 3 | 0 | 67.5 [58.6, 77.2] | 132 [131, 133] | 1,891 [1,640, 2,166] | 1,513 [1,277, 1,773] |
| `exactdocs` (`bm25`) | 96 of 120, 80.0% [72.5, 86.7] | 2, 1.7% [0.0, 4.2] | 12 | 3.95 [3.66, 4.25] | 28.7 [25.4, 32.5] | 32,059 [29,046, 35,629] | 751 [661, 859] | 246 [176, 341] |
| `exactdocs` (`served`) | 85 of 120, 70.8% [62.5, 78.3] | 4, 3.3% [0.8, 6.7] | 12 | 2.97 [2.68, 3.28] | 26.4 [23.4, 29.7] | 25,100 [22,595, 27,866] | 668 [596, 748] | 210 [164, 264] |
| `grounded-docs` | 78 of 120, 65.0% [56.7, 73.3] | 4, 3.3% [0.8, 6.7] | 9 | 3.03 [2.71, 3.38] | 25.3 [22.7, 28.2] | 19,730 [14,918, 26,281] | 619 [562, 684] | 149 [123, 179] |

`none` also refused 11 of the 100 answerable questions; no arm with a tool refused any. Every table
is in `evals/results/agent-arms-local.md`.

The paired differences on the same 120 questions, accuracy by McNemar's test and the rest by a
permutation test. **Bold** is significant at 5%. The Holm column corrects the three main accuracy
comparisons.

| Compared | Accuracy (points) | Gained / lost | p | Holm | Time (s) | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|
| `bm25` with `none` | **+64.2** [+55.0, +72.5] | 78 / 1 | 1.3e-22 | 4.0e-22 | **-38.8** [-48.5, -29.7] | **+31,927** [+28,914, +35,497] | **-1,140** [-1,414, -884] |
| `grounded-docs` with `none` | **+49.2** [+38.3, +59.2] | 63 / 4 | 5.9e-15 | 1.2e-14 | **-42.2** [-51.8, -33.4] | **+19,598** [+14,786, +26,148] | **-1,272** [-1,538, -1,028] |
| `grounded-docs` with `bm25` | **-15.0** [-25.0, -5.0] | 10 / 28 | 0.0034 | 0.0034 | -3.4 [-7.5, +0.3] | **-12,329** [-17,586, -5,553] | **-132** [-242, -40] |
| `served` with `none` | **+55.0** [+45.0, +65.0] | 70 / 4 | 6.8e-17 | | **-41.1** [-50.4, -32.6] | **+24,968** [+22,463, +27,735] | **-1,223** [-1,482, -985] |
| `served` with `bm25` | -9.2 [-18.3, +0.0] | 10 / 21 | 0.0501 | | -2.3 [-6.1, +0.9] | **-6,959** [-9,598, -4,404] | -83 [-186, -1] |
| `grounded-docs` with `served` | -5.8 [-15.0, +4.2] | 14 / 21 | 0.24 | | -1.1 [-3.4, +1.1] | **-5,370** [-9,640, +391] | -49 [-109, +5] |

### The gap between the tools rests on the judge

The 15 points between ExactDocs and Grounded Docs should not be read as a result about the tools.

- The judge also counts the facts each answer states. By that count the arms are close: 80 of the
  100 answerable questions have every listed fact with `bm25`, 89 with `served` and 81 with
  Grounded Docs.
- It still graded 51 of those 250 answers below `correct`: 10, 20 and 21. In the same position
  `glm-5.3` did so for 3 of 127 answers in the recorded run.
- The reasons it gives for the answers on which the two tools differ mostly say that the answer adds
  something "not in the documentation". The judge sees only the sections that answer the question,
  not the whole documentation. Several of the additions it called invented are in the pinned docs:
  Electron 38's `win.setShape` and its release dates, Electron 45's `shim.bounce`, TanStack Query
  4's `throttleTime`, `withDevtools` in TanStack Query 5.90 and `z.formatError` in Zod 4.0.
- So an arm whose answers carry more true detail loses more. This fell harder on Grounded Docs and
  on `served` than on `bm25`.

Two recounts show how much depends on it. They were chosen after seeing the results, so they are a
check and not a finding:

| Counted as right | `none` | `bm25` | `served` | `grounded-docs` | `grounded-docs` with `bm25` | `served` with `bm25` |
|---|---|---|---|---|---|---|
| As judged | 19 | 96 | 85 | 78 | -15.0 [-25.0, -5.0], p 0.0034 | -9.2 [-18.3, +0.0], p 0.0501 |
| Also `partially_correct` with every listed fact | 19 | 104 | 102 | 96 | -6.7 [-15.8, +2.5], p 0.15 | -1.7 [-9.2, +5.8], p 0.66 |
| Every listed fact stated, or a right refusal | 18 | 95 | 101 | 91 | -3.3 [-12.5, +5.8], p 0.47 | +5.0 [-1.7, +11.7], p 0.17 |

### What it adds

- **Documentation helps this model a lot**, under every count: at least 49 points with either tool.
  Without it, it was right on 16% of the questions and wrote 2.5 to 3 times as many output tokens,
  most of them thinking. The two earlier agents gained with both tools as well.
- **Without documentation it was also slower**, 67.5 s against 25 to 29 s. `kimi-k3` leaned that way
  too; `gpt-oss:120b` was faster without.
- **Answers true only of another version** were 16 without a tool, and 2 with `bm25` and 4 each with
  `served` and Grounded Docs.
- **Which tool is more accurate stays open.** The two earlier agents were level on 60 questions.
  Here the judged gap favours ExactDocs, and it shrinks to nothing significant when the judge's
  slip is taken out. No default changes because of this run, and it supports no claim that one tool
  beats the other.
- **Grounded Docs is cheaper for the model to read:** 38% fewer input tokens than `bm25`, although
  its tool results are larger (8,298 tokens a question against 2,936). ExactDocs' list of 11 tools,
  4,124 tokens, goes with every request; Grounded Docs' five are 864.

### Limits of this run

- One model answered and judged, and may favour its own answers. It agreed with `glm-5.3` on 38 of 50
  answers and was the stricter one on the others
  ([Checking the local judge](judge.md#checking-the-local-judge-734)). Compare these accuracies
  with each other only, not with the runs above.
- No person has labelled any answer. The labels in the repository come from a Claude model.
- The model thought at its server's default. One request could write at most 8,000 tokens, in every
  arm. One `none` answer reached that and counts as a miss.
- The Mac that ran the benchmark was asleep for most of about two hours. Requests cut off by that were
  sent again, and the times leave out the retries. Other work ran on it too, so read the times as
  rough.
- The `context7` arm did not run.

### Running it again

The requests went through a small local proxy, as in
[#734's run](result-shapes.md#running-it-again). This one also streamed from the server, whose
gateway drops a request that is silent for 125 s, set the 8,000-token cap and turned fallbacks off.
Every answer's header named `qwen4-35b-a3b`, with no fallback. Paths in the report that held the
home folder's name were changed to `/home/user`.

```bash
OLLAMA_BASE_URL=<server>/v1 OLLAMA_API_KEY=... just agent-bench run \
  --agent-model ollama:qwen4-35b-a3b --judge-model ollama:qwen4-35b-a3b \
  --arm none,exactdocs,grounded-docs --grounded-docs full-text \
  --retrieval bm25:mode=bm25 --retrieval served:mode=bm25,shape=served \
  --part held-out --per-stratum 4 --seed 495 --concurrency 2 \
  --report reports/evals/agent-arms-local.json --resume
```
