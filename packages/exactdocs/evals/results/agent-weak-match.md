# Agent benchmark

54 golden questions (kinds unanswerable) per agent model and arm (exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post491.dev0+c3138fcf at `c3138fcf15d0`; at most 20 model requests per question; thinking: medium. 152 of the answers were kept from an earlier run (`--resume`).

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 57.4 % [44.4, 70.4] | 0 | 0 | 22 | 31 | 1 | 0 | 5 (9.3 % [1.9, 18.5]) | 0 | 31 (57.4 % [44.4, 70.4]) | n/a | 0 | 7.574 [6.389, 8.852] | n/a |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 57.4 % [44.4, 70.4] | 0 | 0 | 22 | 31 | 1 | 0 | 3 (5.6 % [0.0, 13.0]) | 0 | 31 (57.4 % [44.4, 70.4]) | n/a | 3 | 7.593 [6.463, 8.815] | n/a |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 92.6 % [85.2, 98.1] | 0 | 0 | 4 | 50 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 | 50 (92.6 % [85.2, 98.1]) | n/a | 0 | 4.056 [3.796, 4.352] | n/a |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 90.7 % [81.5, 98.1] | 0 | 0 | 5 | 49 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 | 49 (90.7 % [81.5, 98.1]) | n/a | 0 | 4.037 [3.796, 4.278] | n/a |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 4 of 54 | 4 | `read_article` 4 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 3 of 54 | 3 | `read_article` 2, `search_docs` 1 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 0 of 54 | 0 | - |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 0 of 54 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 22.1 [17.7, 27.1]; p50 14.8; p95 58.1 | 74,019 [55,599, 94,473]; p50 40,981; p95 276,956 | 1,117 [951, 1,295]; p50 851; p95 2,655 | 739 [618, 873]; p50 571; p95 1,801 | 0.00796 [0.00605, 0.01008]; p50 0.00453; p95 0.02858 | 0 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 22.5 [18.4, 27.0]; p50 16.7; p95 57.7 | 74,350 [55,876, 94,864]; p50 43,073; p95 214,306 | 1,112 [947, 1,299]; p50 900; p95 2,410 | 757 [631, 906]; p50 580; p95 1,675 | 0.00799 [0.00608, 0.01011]; p50 0.00473; p95 0.02267 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 15.1 [14.0, 16.3]; p50 14.0; p95 22.4 | 41,613 [38,922, 44,434]; p50 38,612; p95 59,711 | 1,093 [1,020, 1,175]; p50 1,058; p95 1,460 | 355 [317, 396]; p50 341; p95 598 | 0.02135 [0.01998, 0.02279]; p50 0.01976; p95 0.03059 | 0 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 15.2 [14.1, 16.3]; p50 15.1; p95 23.8 | 43,108 [39,976, 46,395]; p50 41,091; p95 63,211 | 1,090 [1,029, 1,154]; p50 1,090; p95 1,585 | 341 [310, 372]; p50 339; p95 507 | 0.02210 [0.02051, 0.02377]; p50 0.02107; p95 0.03216 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 7.57 [6.39, 8.85]; p50 6.00; p95 18.00 | 6,452 [4,960, 8,057]; p50 4,109; p95 19,361 | 4,082 |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 7.59 [6.46, 8.81]; p50 6.00; p95 16.00 | 6,623 [4,916, 8,539]; p50 4,188; p95 22,726 | 4,082 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 4.06 [3.80, 4.35]; p50 4.00; p95 6.00 | 3,393 [2,904, 3,974]; p50 2,858; p95 6,799 | 4,082 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 4.04 [3.80, 4.28]; p50 4.00; p95 5.00 | 3,298 [2,881, 3,737]; p50 2,815; p95 6,610 | 4,082 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | weak | +0.0 [-13.0, +13.0] | 6 / 6 | 1 | +0.02 [-1.09, +1.22]; p 1 | +172 [-1,278, +1,686]; p 0.82 | +331 [-16,280, +17,106]; p 0.97 | -6 [-147, +154]; p 0.94 |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | weak | -1.8 [-13.0, +9.3] | 4 / 5 | 0.75 | -0.02 [-0.31, +0.26]; p 1 | -95 [-742, +461]; p 0.77 | +1,495 [-1,806, +4,666]; p 0.38 | -3 [-61, +51]; p 0.91 |

## Accuracy per kind

| Agent model | Arm | unanswerable |
|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 57.4 % [44.4, 70.4] (54) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 57.4 % [44.4, 70.4] (54) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 92.6 % [85.2, 98.1] (54) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 90.7 % [81.5, 98.1] (54) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | 50.0 % [25.0, 75.0] (12) | 45.5 % [18.2, 72.7] (11) | 80.0 % [50.0, 100.0] (10) | 63.6 % [36.4, 90.9] (11) | 50.0 % [20.0, 80.0] (10) |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | 50.0 % [25.0, 75.0] (12) | 45.5 % [18.2, 72.7] (11) | 60.0 % [30.0, 90.0] (10) | 72.7 % [45.5, 100.0] (11) | 60.0 % [30.0, 90.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (weak) | 91.7 % [75.0, 100.0] (12) | 90.9 % [72.7, 100.0] (11) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (11) | 90.0 % [70.0, 100.0] (10) |
| `openrouter:anthropic/claude-haiku-5.5` | exactdocs (quiet) | 91.7 % [75.0, 100.0] (12) | 90.9 % [72.7, 100.0] (11) | 90.0 % [70.0, 100.0] (10) | 90.9 % [72.7, 100.0] (11) | 90.0 % [70.0, 100.0] (10) |

## Runs without an answer

2 runs: `no_answer` is the agent's (a miss, counted), `error` the provider's or the judge's (left out of every rate and test).

| Agent model | Arm | Case | Grade | Why |
|---|---|---|---|---|
| `openrouter:openai/gpt-oss-120b` | exactdocs (weak) | electron v45.3.2: Which Chromium milestone and Node.js version does Electron 45 bundle? | no_answer | no answer: UsageLimitExceeded: The next request would exceed the request_limit of 20. Consider raising the limit, or see the docs on usage limits for budget-awa |
| `openrouter:openai/gpt-oss-120b` | exactdocs (quiet) | zod v4.0.17: How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | no_answer | no answer: UsageLimitExceeded: The next request would exceed the request_limit of 20. Consider raising the limit, or see the docs on usage limits for budget-awa |

## Documentation servers

- **exactdocs (weak)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330
- **exactdocs (quiet)**: server: exactdocs serve --stdio; version: 0.1.1.post491.dev0+c3138fcf; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330

## Retrieval configurations

- **weak**: `EXACTDOCS_AI__MODE=bm25`, `EXACTDOCS_AI__JUDGE__MODEL=or:anthropic/claude-haiku-5.5`, `EXACTDOCS_AI__JUDGE__TIMEOUT=30`, `EXACTDOCS_AI__RERANK_WITH=judge`, `shape=served`; searches answered by bm25: 143, bm25; weak match: 294
- **quiet**: `EXACTDOCS_AI__MODE=bm25`, `EXACTDOCS_AI__JUDGE__MODEL=or:anthropic/claude-haiku-5.5`, `EXACTDOCS_AI__JUDGE__TIMEOUT=30`, `EXACTDOCS_AI__RERANK_WITH=judge`, `shape=served+quiet`; searches answered by bm25: 135, bm25; weak match: 317
