# The judge grades on the facts a question asks for

!!! abstract "TL;DR"
    - Each golden case splits its facts into `facts` (what the question asks for) and
      `extra_facts` (the rest of a complete answer). `correct` needs every asked fact; the extra
      ones only count in a completeness score.
    - The judge gets the answering sections' text, verbatim at the pinned commit, so a fuller
      quote of the documentation is not taken for an invention.
    - Recorded answers are judged again with `just agent-bench rejudge`, not run again. The
      unanswerable cases keep their grade.
    - The judge stays `glm-5.3` with its default thinking. The recorded run was judged again,
      and #733's runs after it (#734).

| | |
|---|---|
| **Status** | Accepted, 2026-12-11 |
| **Scope** | `evals/golden/cases/*.yaml`, `agent_bench/judge.py`, `harness.py`, `report.py`, `cli.py` (`rejudge`), `results/agent.json` |
| **Issue** | #749 |
| **Decided by** | The owner's standing rule: the best retrieval-quality signal without making the app harder to set up |

## Context

#733 read the 46 `exactdocs` answers the judge did not count in the recorded run. 32 answered the
question and lacked only a fact the case lists and the question does not ask for. The agent is
told to answer briefly, and `correct` needed every listed fact. The judge also saw the reference
and never the documentation, so it twice graded text quoted from the pinned docs as invented.

## Decision

**Two lists in the case, not marks on one.** `expected_output.facts` keeps its meaning ("a
correct answer must contain these") and now holds only the asked facts. The rest moved to
`extra_facts`. Indices into one list (`asked: [1, 3]`) were rejected: a reviewer reads the YAML,
and a renumbered fact would silently change the grade. Every other reader of `facts` (the text
scorer's facts found, the golden review sheet) reads both lists, so their numbers do not move.

**A mechanical rule, applied to every case.** The rule is in
[The golden set](../evals/golden-set.md#asked-and-extra-facts): a fact is asked when the
question explicitly asks for it, and when in doubt it is asked. All 267 answerable cases were
split, and a second labeller re-split 20% blind (kappa 0.95).

**Completeness next to accuracy, not instead of it.** The judge returns `facts_stated` (asked
and extra together), and the report gives the share per answer and its mean per cell. Accuracy
says whether the question was answered; completeness says how fully.

**The answering sections, verbatim.** `bench_dataset` reads each expected section (alternatives
included) from the golden cache, cut as `golden-validate` cuts it, with its subsections. That adds
about 500 tokens a prompt on the 60 questions. The judge's instructions say that what the
documentation says is not invented.

**Judging again, not running again.** `rejudge` keeps every answer, tool call and cost, and
replaces only the judgement. It leaves an unanswerable case's grade alone: it has no facts and
no sections, so a second judgement could only add the judge's noise. The same goes for runs
without an answer.

**The same judge model, its default thinking.** The recorded runs were judged by `glm-5.3`
(on Ollama Cloud for the first, OpenRouter for #733's), and the new judgement uses
`openrouter:z-ai/glm-5.3`. A pilot with `thinking: low` wrote a few dozen output tokens a
judgement instead of thousands, but graded `correct` an answer that left out an asked fact, so
the default stays.

**What was judged again.** A judgement cost about $0.006, mostly its thinking tokens, against a
$3 budget. All 299 answerable answers of the recorded run were judged again ($1.82). #733's runs
(`agent-shapes-run-a.json`, `-run-b.json`) were not at first: the provider account ran out of
credit on the first of them. They were judged again later the same day, with the same judge, for
#734 ([Result shapes](../benchmark/agent/result-shapes.md#with-models)). `rejudge
--agent-model --retrieval --out` judges part of a run when the budget allows only that.

## Consequences

- Accuracy numbers judged before and after this change are not comparable. The history page
  keeps both, each with its judge, and the runs page says when a run was judged again.
- The agreement check on [The judge, checked](../benchmark/agent/judge.md) measured the old
  rubric. Its sheet now shows the extra facts too, and a new hand check is needed for the new one.
- A new golden case needs its facts split. `golden-validate` refuses extra facts on an
  unanswerable case.
- No change to the app or its setup: everything is in `packages/exactdocs/evals/`.
