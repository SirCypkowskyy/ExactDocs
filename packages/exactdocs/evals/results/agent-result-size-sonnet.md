# Agent benchmark

60 golden questions (2 per kind and project, seed 495) per agent model and arm (exactdocs); judge `openrouter:z-ai/glm-5.3`; ExactDocs 0.1.1.post500.dev0+eb483fb4 at `eb483fb43ad7`; at most 20 model requests per question; thinking: medium. 132 of the answers were kept from an earlier run (`--resume`).

## Quality

| Agent model | Arm | Accuracy | Correct | Partial | Wrong | Refused | No answer | Errors | Wrong for the version | Refused, answerable | Correct refusals, unanswerable | Read the answer | Read another version | Tool calls/q | Completeness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 93.3 % [86.7, 98.3] | 47 | 3 | 1 | 9 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 9 (90.0 % [70.0, 100.0]) | 40.0 % [26.0, 54.0] | 0 | 2.95 [2.733, 3.167] | 90.8 % [86.0, 95.2] |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 91.7 % [83.3, 98.3] | 45 | 4 | 1 | 10 | 0 | 0 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 10 (100.0 % [100.0, 100.0]) | 60.0 % [46.0, 74.0] | 0 | 2.067 [1.967, 2.183] | 92.2 % [87.3, 96.3] |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 90.9 % [77.3, 100.0] | 16 | 2 | 0 | 4 | 0 | 38 | 0 (0.0 % [0.0, 0.0]) | 0 (0.0 % [0.0, 0.0]) | 4 (100.0 % [100.0, 100.0]) | 55.6 % [33.3, 77.8] | 0 | 2.045 [1.773, 2.318] | 93.1 % [83.8, 100.0] |

## Tool errors

Tool calls the server refused or could not answer (an argument it does not take, a path the version lacks...), over the answered questions. Each costs the agent a turn, and the harness ends a run whose tool fails twice.

| Agent model | Arm | Runs with a tool error | Tool errors | By tool |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 0 of 60 | 0 | - |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 0 of 22 | 0 | - |

## Cost per question

Each: mean [95% interval of the mean]; median; 95th percentile, over the questions without a provider failure. Wall time leaves out the time lost to provider retries.

| Agent model | Arm | Wall time (s) | Input tokens | Output tokens, thinking included | Thinking tokens | USD | Retried requests |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 6.2 [5.8, 6.5]; p50 5.8; p95 8.8 | 33,731 [31,746, 35,714]; p50 37,026; p95 41,579 | 578 [528, 630]; p50 552; p95 949 | 3 [1, 5]; p50 0; p95 25 | 0.07324 [0.06900, 0.07747]; p50 0.07976; p95 0.09026 | 0 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 5.0 [4.8, 5.3]; p50 4.9; p95 7.4 | 25,327 [24,341, 26,434]; p50 24,330; p95 33,057 | 546 [510, 585]; p50 531; p95 733 | 1 [0, 2]; p50 0; p95 0 | 0.05611 [0.05398, 0.05850]; p50 0.05407; p95 0.07188 | 0 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 8.2 [7.4, 9.2]; p50 7.5; p95 11.6 | 23,178 [21,190, 25,404]; p50 22,417; p95 32,998 | 555 [519, 592]; p50 550; p95 706 | 0 [0, 0]; p50 0; p95 0 | 0.05191 [0.04770, 0.05659]; p50 0.05061; p95 0.07314 | 0 |

## Tool results

Estimated tokens (characters / 4) of the tool results the model was handed, per question, and of the tool list every model request carries.

| Agent model | Arm | Tool calls | Tool-result tokens | Tool list tokens |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 2.95 [2.73, 3.17]; p50 3.00; p95 4.00 | 2,618 [2,387, 2,856]; p50 2,524; p95 4,070 | 4,082 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 2.07 [1.97, 2.18]; p50 2.00; p95 3.00 | 2,273 [2,062, 2,500]; p50 2,243; p95 3,542 | 4,082 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 2.04 [1.77, 2.32]; p50 2.00; p95 3.00 | 1,228 [999, 1,484]; p50 942; p95 2,154 | 4,082 |

In brackets: the 95% interval, a percentile bootstrap over the questions (10,000 resamples, seed 489); with a few dozen questions per kind or project, theirs are wide.

## Against the first retrieval configuration

Accuracy against the arm's first retrieval configuration, for the same agent model and the questions both answered: the difference in points, its paired bootstrap interval and the p-value of McNemar's test (mid-p); tool calls and tokens by a paired sign-flip permutation test. **Bold**: significant at 5%.

| Agent model | Arm | Against | Accuracy difference | Gained / lost | p | Tool calls | Tool-result tokens | Input tokens | Output tokens |
|---|---|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | bm25 | -1.7 [-8.3, +5.0] | 2 / 3 | 0.69 | **-0.88** [-1.10, -0.67]; p 0.0001 | **-345** [-594, -95]; p 0.0097 | **-8,404** [-10,244, -6,494]; p 0.0001 | -32 [-65, +1]; p 0.066 |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | bm25 | +0.0 [-13.6, +13.6] | 1 / 1 | 1 | **-0.86** [-1.27, -0.41]; p 0.0037 | **-1,178** [-1,638, -750]; p 0.0001 | **-8,462** [-11,522, -5,384]; p 0.0001 | -25 [-87, +33]; p 0.44 |

## Accuracy per kind

| Agent model | Arm | conceptual | cross-page | how-to | identifier-lookup | unanswerable | version-change |
|---|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 90.0 % [70.0, 100.0] (10) | 80.0 % [50.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 100.0 % [100.0, 100.0] (10) | 90.0 % [70.0, 100.0] (10) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 75.0 % [25.0, 100.0] (4) | 75.0 % [25.0, 100.0] (4) | 100.0 % [100.0, 100.0] (4) | 100.0 % [100.0, 100.0] (4) | 100.0 % [100.0, 100.0] (4) | 100.0 % [100.0, 100.0] (2) |

## Accuracy per project

| Agent model | Arm | electron | pydantic | starlette | tanstack-query | zod |
|---|---|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (bm25) | 75.0 % [50.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (served) | 83.3 % [58.3, 100.0] (12) | 83.3 % [58.3, 100.0] (12) | 91.7 % [75.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) | 100.0 % [100.0, 100.0] (12) |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | 80.0 % [50.0, 100.0] (10) |  |  |  | 100.0 % [100.0, 100.0] (12) |

## Runs without an answer

38 runs: `no_answer` is the agent's (a miss, counted), `error` the provider's or the judge's (left out of every rate and test).

| Agent model | Arm | Case | Grade | Why |
|---|---|---|---|---|
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | electron v38.0.0: Are webContents.goBack and canGoBack still the way to navigate history? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | electron v45.3.2: Our CI installs with npm --ignore-scripts. Does the Electron binary still get downloaded? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.14.3: In what order do stacked BeforeValidator, WrapValidator and AfterValidator run in Annotated? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: Why is model_validate_json faster than calling json.loads and then model_validate? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v1.10.22: How do I make a model immutable and hashable, and will mypy catch assignments? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: How do I replace parse_obj_as(List[Item], data) in v2? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: How do I keep unknown keys passed to a model and read them back? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: How do I validate a list of TypedDicts without defining a BaseModel? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v1.10.22: How do I create a model from an ORM object? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.14.3: Which config keys decide whether input may use the field name, the alias, or both? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.14.3: Can model_dump output MessagePack directly? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: How do I validate a partial JSON string while it is still being streamed? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: My v1 model uses a __root__ field; what is the v2 way to define a custom root type? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | pydantic v2.5.3: Where did BaseSettings go after upgrading to v2? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 1.10.0: If the first of several background tasks raises, do the others still run? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 1.10.0: Unhandled exceptions return a 500 without Access-Control-Allow-Origin, so the browser hides the error. How do I fix that? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.27.0: In a Jinja template, how do I link to a CSS file served by a mounted StaticFiles app? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.52.1: How do I feed SessionMiddleware a secret key from the environment without it showing up in logs? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.27.0: How can a route accept an ISO datetime in the URL and give my handler a datetime object? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.27.0: How do I restrict an endpoint to admins and hide it with a 404 from everyone else? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.27.0: In a class-based websocket handler, what hooks can I override and what does the disconnect hook receive? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 1.10.0: What status does a client get when its upload is over the RequestBodyLimitMiddleware limit? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.27.0: How do I send a 103 Early Hints response? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.52.1: How do I cap the total request body size for the whole app, uploads included? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 0.52.1: Since when can lifespan state be read as request.state["key"]? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | starlette 1.10.0: Which HTTP client library does TestClient need now? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | tanstack-query v4.36.1: My disabled query reports status loading but nothing is being fetched, how can both be true? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | tanstack-query v5.90.3: Why does my component not re-render when isFetching changes if I never read it? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | tanstack-query v4.36.1: How do I refetch only the first page of an infinite query from a QueryClient call? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |
| `openrouter:anthropic/claude-sonnet-5.5` | exactdocs (rerank) | tanstack-query v5.90.3: How do I stream useSuspenseQuery results from the server in Next.js without prefetching, and what is the cost? | error | no answer: ModelQuotaExceededError: status_code: 402, model_name: anthropic/claude-sonnet-5.5, body: {'message': 'This request requires more credits, or fewer m |

8 more in the JSON report.

## Documentation servers

- **exactdocs (bm25)**: server: exactdocs serve --stdio; version: 0.1.1.post500.dev0+eb483fb4; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330
- **exactdocs (served)**: server: exactdocs serve --stdio; version: 0.1.1.post500.dev0+eb483fb4; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330
- **exactdocs (rerank)**: server: exactdocs serve --stdio; version: 0.1.1.post500.dev0+eb483fb4; tools: article_outline, list_articles, list_libraries, query-docs, read_article, read_chunk, resolve-library-id, search_all_docs, search_docs, view_article, view_search; tool_list_chars: 16330

## Retrieval configurations

- **bm25**: `EXACTDOCS_AI__MODE=bm25`; searches answered by bm25: 70
- **served**: `EXACTDOCS_AI__MODE=bm25`, `shape=served`; searches answered by bm25: 65
- **rerank**: `EXACTDOCS_AI__MODE=bm25`, `EXACTDOCS_AI__JUDGE__MODEL=or:anthropic/claude-haiku-5.5`, `EXACTDOCS_AI__JUDGE__TIMEOUT=30`, `EXACTDOCS_AI__RERANK_WITH=judge`, `shape=served`; searches answered by bm25: 20, bm25; weak match: 6
