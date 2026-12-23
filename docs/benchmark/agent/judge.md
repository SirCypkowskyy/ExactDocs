# The judge, checked

!!! abstract "TL;DR"
    - 50 answers of the recorded run were labelled again by a second model (Claude), blind to
      the arm and to the judge's grade. This is not the human check #348 asks for: the sheet
      for it is in the repository, unfilled.
    - The judge (`glm-5.3`) gave the same grade on 49 of 50 (98%), and the same
      wrong-for-the-version flag on 47 of 50.
    - Counted as the report counts (right or not), they differ on 1 of 50. With the correction
      of Lee et al. the accuracies move by under 3 points: `kimi-k3` 83.3% to 82.6%,
      `gpt-oss:120b` 40.0% to 37.6% with ExactDocs.
    - Agreement says the judge applies its rubric as written. It does not say the rubric is
      right: the rubric counted a brief, right answer as a miss, and the judge could not see the
      documentation ([Why the wrong answers are wrong](failures.md)).
    - Both are fixed in #749, and the recorded run was judged again. Apart from the local
      judge's section, this page measures the first judgement, on the old rubric. The new grades have not been checked
      against labels yet.
    - The local judge of the #734 run agrees with `glm-5.3` on 38 of the 50 for right or not, and is
      the stricter one on the other 12: [below](#checking-the-local-judge-734).

## What was done

```bash
just agent-bench sample --report packages/exactdocs/evals/results/agent.json --size 50
just agent-bench agreement --report packages/exactdocs/evals/results/agent.json \
  --labels packages/exactdocs/evals/results/agent-labels-model.yaml
```

- `sample` drew 50 judged answers (seed 0) over the three arms and both agent models: 20 of
  `exactdocs`, 18 of `none`, 12 of `grounded-docs`.
- Each was labelled from what the judge was given: the question, version, kind, reference,
  facts and the answer with tool names removed. The labels are in
  `evals/results/agent-labels-model.yaml`.
- The rater is a language model, as the judge is. Two models agreeing is weaker evidence than
  a person agreeing with either, since they can share a blind spot.
- Not fully blind: the same rater had read the judge's reasons for the 46 `exactdocs` misses
  before, and some of those answers are in the sample.

## Agreement

| | |
|---|---|
| Same grade (`correct`, `partially_correct`, `wrong`, `refused`) | 49 of 50 (98%) |
| Same right-or-not, as the report counts accuracy | 49 of 50 |
| Same wrong-for-the-version flag | 47 of 50 |

| Second rater | Judge: `correct` | `partially_correct` | `wrong` | `refused` |
|---|---|---|---|---|
| `correct` | 18 | | | |
| `partially_correct` | | 17 | | |
| `wrong` | | | 8 | 1 |
| `refused` | | | | 6 |

- The one difference: asked for an `AsyncIterable` helper in TanStack Query v5.0.0 (the docs
  have none), `kimi-k3` without tools said there is none and named the later release that
  added one. The judge graded `refused`, which counts as right for an unanswerable question;
  the second rater graded `wrong`, since it answers from memory of another version.
- The three flag differences are also judgement calls on answers given without documentation.

## Corrected accuracy

A judge's raw rate is biased by its sensitivity and specificity. Lee et al., *How to Correctly
Report LLM-as-a-Judge Evaluations* ([arXiv 2511.21140](https://arxiv.org/abs/2511.21140)), give
the estimate `(p + q0 - 1) / (q0 + q1 - 1)`, after Rogan and Gladen (1978): `p` the judge's
rate, `q1` its sensitivity and `q0` its specificity on a labelled set.

Against the second rater, the judge counted all 24 right answers right (`q1` = 1.00) and 25 of
the 26 others not right (`q0` = 0.962). The accuracies are the first judgement's, on the old
rubric:

| Agent model | Arm | Judge | Corrected |
|---|---|---|---|
| `gpt-oss:120b` | `none` | 13.3% | 9.8% |
| `gpt-oss:120b` | `exactdocs` | 40.0% | 37.6% |
| `gpt-oss:120b` | `grounded-docs` | 45.0% | 42.8% |
| `kimi-k3` | `none` | 33.3% | 30.6% |
| `kimi-k3` | `exactdocs` | 83.3% | 82.6% |
| `kimi-k3` | `grounded-docs` | 81.7% | 81.0% |

- The correction rests on one differing answer in 50, so its own interval is wide; the paper's
  interval needs the calibration set's size, which 50 model labels do not make worth computing.
- It moves every arm the same way and changes no comparison between arms.

## The human check

`evals/results/agent-labels-sheet.yaml` holds the same 50 answers with blank labels and the
rules at its top. To finish #348's criterion:

1. fill in `grade` and `wrong_version` for each answer, without opening
   `agent-labels-model.yaml` or the report;
2. run `just agent-bench agreement --report packages/exactdocs/evals/results/agent.json
   --labels packages/exactdocs/evals/results/agent-labels-sheet.yaml`;
3. put the person's numbers on this page next to the model's.

## Checking the local judge (#734)

`qwen4-35b-a3b` judged the run in
[The reranked text with a local model](result-shapes.md#the-reranked-text-with-a-local-model-734).
It graded the same 50 answers with today's prompt and facts. The grades are in
`evals/results/agent-judge-local.json`. Both comparisons are between models. No person has labelled
these answers.

| Compared with | Answers | Same grade | Same right-or-not |
|---|---|---|---|
| `glm-5.3`, on today's rubric | 50 | 37 (74%) | 38 (76%, Cohen's kappa 0.50) |
| The Claude model's labels, where the case's facts have not changed since | 17 | 16 | 17 |
| The Claude model's labels, all of them | 50 | 39 (78%) | 41 (82%) |

- The last row is misleading for today's judge. The labels follow the rubric used before #749, and
  33 of the 50 answers belong to cases whose facts changed with it. There a judge that follows
  today's rubric should differ from the label: `glm-5.3` agrees with only 35 of the 50 on it.
- Against `glm-5.3` the local judge is stricter. All 12 answers on which they differ are right for
  `glm-5.3` and not for the local judge. Some of its reasons name a missing extra fact, which the
  rubric says not to count.
- So its accuracies come out lower than `glm-5.3`'s would, and they should be compared only with
  each other. A strictness that falls harder on one configuration would bias that comparison too,
  and this check cannot rule it out.
- #495's run saw that happen. This judge marked down answers that state every fact for adding
  details it was not shown, more often for one tool than for the other
  ([the gap between the tools](findings.md#the-gap-between-the-tools-rests-on-the-judge)).

```bash
just agent-bench agreement --report packages/exactdocs/evals/results/agent-judge-local.json \
  --labels packages/exactdocs/evals/results/agent-labels-model.yaml   # the last row
```

## What agreement does not cover

- **The rubric.** Of the 46 `exactdocs` misses, 32 lacked only a fact the question does not ask
  for. A rater who follows the rubric agrees with the judge on all of them.
- **The documentation.** The judge had the reference and the facts. On one answer it called
  commands that are in the pinned documentation invented.

#749 changed both: `correct` counts the facts the question asks for, and the judge reads the
answering sections ([The judge](../../evals/agent-bench.md#the-judge)). Judged again, 26 of
those 32 answers and both of the judge's errors count
([Judged again](failures.md#judged-again-749)). The sheet `sample` writes now shows each
answer's extra facts, and its header says they need not be stated. Checking the new grades means
labelling a new sample against the new rubric: the 50 labels above follow the old one.
