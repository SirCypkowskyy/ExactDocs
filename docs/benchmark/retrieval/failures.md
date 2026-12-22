# Why the first result is wrong (#732)

!!! abstract "TL;DR"
    - This reads the run of 26 and 27 November 2026. What it found led to #800, and the search
      shipped now answers more of these questions first ([Retrieval results](index.md)). The
      failures of the current run have not been read.
    - BM25 at `default` put a section that answers first for 189 of the 267 answerable questions.
      The other 78 were read one by one: 23 have no answer in the first five results, 55 have one
      that is not first.
    - Two causes that only a model of meaning can fix account for 38 of them: another section on
      the same subject matches the same words (22), or a blog post, release note or migration note
      outranks the guide (16).
    - 24 are lexical and cheap to try: the question's filler (`how do I`, `what`, `my`) matching a
      heading (14), no stemming (5), and identifiers the index cuts another way (5), such as
      `.strict()` kept with its dot.
    - 10 are a question in other words than the section (`reject unknown keys` for
      `extra = 'forbid'`). 9 of those 10 are misses at five: this is what stops recall@5.
    - No failure comes from near-duplicate pages, and one is the golden case's fault.
    - A question that holds an identifier is answered about as well as one in plain language
      (recall@5 92.9% against 89.8%).

In that run recall@5 of BM25 at `default` was 91.4%, and the first result was right for 70.8% of
the 267 answerable questions. This page says what happened in the rest. For each answerable
case whose first result did not answer it, the question, the sections the case expects and the ten
chunks returned were read, with the terms each chunk matched and in which column of the index. Each
case got one cause from a fixed list.

| | |
|---|---|
| Run read | BM25 at `default` of the retrieval run of 26 and 27 November 2026 (`results/retrieval-failures.json`), reproduced on 2 December 2026 on an Apple M1 Pro with the same rank for all 321 cases |
| Reading | `packages/exactdocs/evals/golden/failures.yaml`: the case, its rank, the cause, and what ranked above the answer |
| Read by | an agent, once; no person has checked the causes |
| Checked | `just bench-pages` refuses a reading that does not cover that run: every answerable case not answered first, at the same rank |

A case with several causes has the one that put the first result above the answer. Where a single
change to the search moved a tuning-part case to the top ([below](#what-one-change-does)), the
case has that cause; the held-out part's cases were classified from the reading alone.

## The causes

<!-- bench:retrieval-failures -->
| Cause | What it means |
|---|---|
| `question-words` | The question's filler (`how do I`, `what`, `my`, `the`) matches a heading or chatty text, and a section with none of its subject comes first. |
| `vocabulary` | The question names the thing in other words than the answering section does. |
| `morphology` | The words differ only by an ending (plural, tense): the index does not stem. |
| `tokenisation` | An identifier, a method name or a number is in the section, but the index cuts it another way, so it counts only through the low-weight identifiers column. |
| `related-section` | A section of another article on the same subject (an overview, the older API, a neighbouring feature) matches the question's words as well or better. |
| `sibling-section` | The right article comes first, with other sections of it; the section that answers is not among the ten chunks returned. |
| `long-chunk` | The answer is a small part of a long chunk (a reference page, a table), which the ranking scores low for its length. |
| `blog-or-changelog` | A blog post, release note, changelog or migration note on the same subject outranks the guide or reference section. |
| `near-duplicate` | The same text under another path (another framework's tree, another version's folder) fills the first results. |
| `golden-case` | The first result answers the question as well as the listed sections do, or the case is ambiguous. |
| `other` | None of the above. |

| Cause | miss at 5 | found, not first | all |
|---|---:|---:|---:|
| `question-words` | 4 | 10 | 14 |
| `vocabulary` | 9 | 1 | 10 |
| `morphology` | 4 | 1 | 5 |
| `tokenisation` | 1 | 4 | 5 |
| `related-section` | 2 | 20 | 22 |
| `sibling-section` | 1 | 2 | 3 |
| `long-chunk` | 2 |  | 2 |
| `blog-or-changelog` |  | 16 | 16 |
| `golden-case` |  | 1 | 1 |
| all | 23 | 55 | 78 |

| Cause | conceptual | cross-page | how-to | identifier-lookup | version-change | all |
|---|---:|---:|---:|---:|---:|---:|
| `question-words` | 1 | 3 | 7 | 2 | 1 | 14 |
| `vocabulary` |  | 2 | 4 | 2 | 2 | 10 |
| `morphology` | 3 | 1 | 1 |  |  | 5 |
| `tokenisation` |  | 1 |  | 1 | 3 | 5 |
| `related-section` | 7 | 4 | 2 | 5 | 4 | 22 |
| `sibling-section` | 1 | 1 |  |  | 1 | 3 |
| `long-chunk` |  |  | 1 | 1 |  | 2 |
| `blog-or-changelog` | 6 | 2 |  | 4 | 4 | 16 |
| `golden-case` |  |  | 1 |  |  | 1 |
| all | 18 | 14 | 16 | 15 | 15 | 78 |

| Cause | electron | pydantic | starlette | tanstack-query | zod | all |
|---|---:|---:|---:|---:|---:|---:|
| `question-words` | 6 |  |  | 6 | 2 | 14 |
| `vocabulary` | 1 | 5 | 1 | 1 | 2 | 10 |
| `morphology` | 2 |  | 2 | 1 |  | 5 |
| `tokenisation` | 1 | 1 | 1 |  | 2 | 5 |
| `related-section` | 5 | 5 | 5 | 7 |  | 22 |
| `sibling-section` |  |  | 1 | 1 | 1 | 3 |
| `long-chunk` |  |  |  | 2 |  | 2 |
| `blog-or-changelog` |  | 6 | 2 | 2 | 6 | 16 |
| `golden-case` | 1 |  |  |  |  | 1 |
| all | 16 | 17 | 12 | 20 | 13 | 78 |

| Question | answerable cases | recall@1 | recall@5 | MRR | within 1,000 tokens |
|---|---:|---:|---:|---:|---:|
| holds an identifier | 140 | 71.4% | 92.9% | 0.810 | 46.4% |
| plain language | 127 | 70.1% | 89.8% | 0.780 | 39.4% |

| Case | Kind | Rank | Cause | What ranked above, or what differs |
|---|---|---:|---|---|
| electron v30.0.0: How do I turn off the sandbox for just one window? | `how-to` | - | `question-words` | The first five results are `How do I ...` and FAQ headings; the answer (`Disabling the sandbox for a single process`) is 12th. |
| electron v30.0.0: How do I write my main process as an ES module? | `how-to` | 2 | `question-words` | First: the spellchecker's `How do I ...` heading; the answering section is second. |
| electron v30.0.0: Links with target=_blank open a new Electron window; how do I send them to the default browser? | `how-to` | 3 | `question-words` | First: the spellchecker's `How do I ...` heading. The answer says `shell.openExternal`, not `default browser`. |
| electron v38.0.0: How do I wire up back and forward buttons for a BrowserWindow? | `how-to` | 7 | `question-words` | Five of the first six results are `How do I ...` and FAQ headings; `wire up` and `buttons` are not in the answer. |
| electron v45.3.2: How do I make my main window reopen with the same size and position after a restart? | `how-to` | 2 | `question-words` | First: the FAQ-style heading `How do I put the results of the spellchecker in my context menu?`, which shares only `how do I ... my`. |
| electron v45.3.2: How do I put plain text and HTML on the clipboard in one go from the main process? | `cross-page` | 2 | `question-words` | First: the spellchecker's `How do I put ...` heading; `clipboard.write(data)` is fourth. |
| tanstack-query v4.36.1: How do I save the query cache to localStorage so it survives a reload, and what cacheTime does that need? | `cross-page` | 7 | `question-words` | Twenty-three terms; without the filler `persistQueryClient` is second. |
| tanstack-query v4.36.1: Is there a QueryClient method that returns cached data if present and only fetches when the query is missing? | `identifier-lookup` | - | `question-words` | Nineteen terms, most of them filler (`is there a ... that ... if ... and ... when the`); without them `ensureQueryData` is second. |
| tanstack-query v4.36.1: What happens to cached todos after every component using that query unmounts? | `conceptual` | 3 | `question-words` | First: `What happens when an infinite query needs to be refetched?`, whose heading holds `what happens ... to`. |
| tanstack-query v5.0.0: Can I still pass onSuccess and onError to useQuery? | `version-change` | 2 | `question-words` | First: `Mutation Side Effects`; without `can`, `I`, `and` and `to` the migration note is first. |
| tanstack-query v5.0.0: My v4 infinite query defaulted pageParam in the queryFn signature, what must change and how do I say there is no next page? | `cross-page` | 2 | `question-words` | First: `What if my API doesn't return a cursor?`, whose heading holds `what` and `my`. |
| tanstack-query v5.90.3: What can I pass as queryFn to disable a query while keeping TypeScript happy, and what stops working? | `identifier-lookup` | 4 | `question-words` | Three `What if I want to ...` headings come before the answer; without the filler it is second. |
| zod v4.0.17: How do I attach a title and description to a schema and read them back later? | `how-to` | 4 | `question-words` | First: `Do I need to depend on Zod?`; `.meta()` is 8th, behind three other metadata sections. |
| zod v4.6.7: How do I turn a string input into a number before validating it? | `how-to` | 4 | `question-words` | First: `Do I need to depend on Zod?`; without the filler `Coercion` is second. |
| electron v30.0.0: On Windows, how does my already-running app receive the URL when a myapp:// link is clicked? | `cross-page` | - | `vocabulary` | `already-running app` and `receive the URL` against `second-instance`, `setAsDefaultProtocolClient` and `Deep Links`. |
| pydantic v1.10.22: My validator does not run when the field is omitted; how do I make it run anyway? | `how-to` | - | `vocabulary` | `does not run when the field is omitted` against `Validate Always` and `always=True`; five sections of the v2 plan blog post come first. |
| pydantic v1.10.22: Which Config setting makes a model reject unknown keys instead of dropping them? | `identifier-lookup` | - | `vocabulary` | `reject unknown keys` against `extra = 'forbid'`; the answer is one option in a 5,828-character chunk. |
| pydantic v2.5.3: How do I keep unknown keys passed to a model and read them back? | `how-to` | - | `vocabulary` | `keep unknown keys` and `read them back` against `Extra fields` and `__pydantic_extra__`; the section is 100th. |
| pydantic v2.5.3: How do I map a field to the first element of a nested list in the input? | `identifier-lookup` | - | `vocabulary` | `map a field to the first element of a nested list` against `AliasPath`; the section is 49th. |
| pydantic v2.5.3: My Field(regex=...) with a lookahead stopped working after the upgrade; why? | `version-change` | 6 | `vocabulary` | `lookahead` is nowhere (the docs say `look-around`), and `stopped working after the upgrade` matches a version-policy page. |
| starlette 0.52.1: How do I create an HTTP client once at startup and use it in my request handlers? | `how-to` | - | `vocabulary` | `create an HTTP client once at startup` against `Lifespan State`; the section is 25th. |
| tanstack-query v4.36.1: How do I abort the underlying fetch call when a query is no longer needed? | `how-to` | - | `vocabulary` | `abort the underlying fetch call` against `Query Cancellation` and `AbortSignal`; migration headings with `is no longer` come first. |
| zod v4.6.7: Can I parse an object graph that contains a reference back to itself? | `version-change` | 4 | `vocabulary` | `an object graph that contains a reference back to itself` against `Recursive objects` and `Cyclical inputs`. |
| zod v4.6.7: How do I get error messages in French and print a ZodError as readable text? | `cross-page` | - | `vocabulary` | `in French` and `readable text` against `Internationalization`, `locales` and `z.prettifyError()`. |
| electron v30.0.0: How do I call a main-process function from the renderer and await its result without exposing ipcRenderer? | `cross-page` | - | `morphology` | `exposing` against `Expose` in the heading `2. Expose ipcRenderer.invoke via preload`; with stemming the section is second. |
| electron v30.0.0: Why does Electron split an app into several processes instead of one? | `conceptual` | - | `morphology` | `processes` against `process` in `Why not a single process?` and `The multi-process model`; with stemming the section is fifth. |
| starlette 0.27.0: Can I keep request-specific flags as attributes on my ASGI middleware object? | `conceptual` | - | `morphology` | `attributes`, `flags` and `object` against `stateless` and `instance`; the right article fills the top ten with other sections, and with stemming the section is first. |
| starlette 0.27.0: How do I restrict an endpoint to admins and hide it with a 404 from everyone else? | `how-to` | 2 | `morphology` | `admins` against `admin`; with stemming the section is first. |
| tanstack-query v5.0.0: Why does an infinite query refetch all its pages one by one instead of in parallel? | `conceptual` | - | `morphology` | `refetch` and `pages` against `refetched` and `page`; with stemming the section is third. |
| electron v38.0.0: Which Chromium and Node.js versions does Electron 38 move to compared with Electron 30? | `version-change` | - | `tokenisation` | `38` and `30` are in the timeline table only as `38.0.0` and `30.0.0`, which count through the identifiers column alone; the table is a 4,933-character chunk. |
| pydantic v2.14.3: Which config keys decide whether input may use the field name, the alias, or both? | `identifier-lookup` | 3 | `tokenisation` | `config` and `alias` are in the answer mostly inside `ConfigDict`, `validate_by_alias` and `by_name`, which count through the identifiers column alone. |
| starlette 1.10.0: Can I still register startup handlers with on_startup or @app.on_event? | `version-change` | 3 | `tokenisation` | `@app.on_event` is cut into `app.on_event`, `app`, `on` and `event`; the release note writes `on_event()`, which none of them matches as a word. |
| zod v4.0.17: What should I use instead of .strict() and .passthrough() on objects? | `version-change` | 2 | `tokenisation` | The heading writes `.strict()` and `.passthrough()`: the index keeps the leading dot, so `strict` and `passthrough` match the identifiers column alone. |
| zod v4.6.7: How do I get per-field error messages for a flat form when safeParse fails? | `cross-page` | 5 | `tokenisation` | The answer writes `.safeParse()`: with the leading dot kept, `safeParse` matches the identifiers column alone. |
| electron v30.0.0: Inside a sandboxed preload script, what can require() actually load? | `identifier-lookup` | 3 | `related-section` | Sections on preload scripts in three other tutorials match `preload`, `script` and `sandboxed` as well. |
| electron v30.0.0: What do I need on the signing side before autoUpdater can update my Mac app? | `cross-page` | 2 | `related-section` | Two other `autoUpdater` sections come first; the answer says `macOS`, the question `Mac`. |
| electron v38.0.0: How do I copy one webContents' back/forward history into a new window? | `identifier-lookup` | 3 | `related-section` | The `webContents` reference, which holds the older history methods, matches `webContents`, `back`, `forward` and `history` more often. |
| electron v38.0.0: How do I stop people from running my packaged app as plain Node with ELECTRON_RUN_AS_NODE? | `cross-page` | 5 | `related-section` | The environment variable's own section (`ELECTRON_RUN_AS_NODE`) matches the identifier; the fuse that turns it off is named `runAsNode`. |
| electron v38.0.0: If I stay on an older Electron major, how long will it keep getting fixes? | `conceptual` | 3 | `related-section` | The versioning page's sections on backports and stabilization branches share `older`, `major` and `fixes`. |
| pydantic v1.10.22: How do I make a model immutable and hashable, and will mypy catch assignments? | `cross-page` | 5 | `related-section` | The mypy plugin's introduction and the VS Code page's mypy section come before any of the three parts. |
| pydantic v2.14.3: How do I give a TypedDict its own pydantic config without type checker errors? | `how-to` | 3 | `related-section` | Three sections that name `TypedDict` and `config` in their headings (usage errors, standard library types) come first. |
| pydantic v2.14.3: In what order do stacked BeforeValidator, WrapValidator and AfterValidator run in Annotated? | `conceptual` | 2 | `related-section` | First: `Mapping from BeforeValidator, AfterValidator and WrapValidator` (the experimental pipeline API), whose heading holds all three names. |
| pydantic v2.14.3: What annotation drops invalid items from a list instead of failing the whole list? | `identifier-lookup` | 2 | `related-section` | First: `Failing early with FailFast`, whose heading holds `failing`; the answer (`OnErrorOmit`) is second. |
| pydantic v2.5.3: How do I validate a list of TypedDicts without defining a BaseModel? | `how-to` | 2 | `related-section` | First: `Dataclasses, TypedDicts, and more` on the page `Why use Pydantic?`, whose heading holds `TypedDicts`. |
| starlette 0.27.0: Are on_startup and on_shutdown still the recommended way to run setup code? | `version-change` | 2 | `related-section` | First: a third-party package's entry (`Starlette Bridge`) that names both events and says `still`. |
| starlette 0.27.0: How do I require an auth scope on a websocket route, and what status does a denied client get? | `cross-page` | 4 | `related-section` | Three WebSocket sections (endpoints, test client, the WebSocket class) outrank `Permissions` and `WebSocket Routing`. |
| starlette 0.52.1: Can I attach middleware to one Route without wrapping it in a Mount? | `version-change` | 2 | `related-section` | First: `Working with Router instances`, which shares `route`, `without`, `wrapping` and `mount`. |
| starlette 1.10.0: If the first of several background tasks raises, do the others still run? | `conceptual` | 2 | `related-section` | First: `Thread Pool`, which shares `several`, `background`, `tasks` and `run`. |
| starlette 1.10.0: Unhandled exceptions return a 500 without Access-Control-Allow-Origin, so the browser hides the error. How do I fix that? | `conceptual` | 2 | `related-section` | First: `Errors and handled exceptions`, which shares `exceptions`, `500` and `error`. |
| tanstack-query v4.36.1: After upgrading, useQuery with a plain string key breaks, what changed about keys? | `version-change` | 2 | `related-section` | First: the caching guide's example, which repeats `todos` and `fetchTodos` far more often than the migration note. |
| tanstack-query v4.36.1: How can I register a default queryFn for every query under the posts key? | `identifier-lookup` | 3 | `related-section` | First: the guide to a default query function for every query, on the React page and again on the Vue page. |
| tanstack-query v4.36.1: My disabled query reports status loading but nothing is being fetched, how can both be true? | `conceptual` | 4 | `related-section` | `isInitialLoading`, the `useQuery` reference and a community post share `disabled`, `status` and `loading`. |
| tanstack-query v4.36.1: What is the default cacheTime of useQuery? | `identifier-lookup` | 2 | `related-section` | First: the prefetching guide's introduction, which names `cacheTime` and `useQuery` once each. |
| tanstack-query v4.36.1: Which npm package do I install for React Query v4, and where are the devtools now? | `version-change` | 3 | `related-section` | First: `Install and Import the Devtools`, then the v3 migration note on the devtools package. |
| tanstack-query v5.90.3: Why does my component not re-render when isFetching changes if I never read it? | `conceptual` | - | `related-section` | A community post on render optimisations and three other sections share `re-render` and `isFetching`; `tracked properties` is 15th. |
| tanstack-query v5.90.3: Why does my query refetch every time the window gets focus? | `conceptual` | 6 | `related-section` | React Native's focus sections and migration notes share `refetch`, `window` and `focus`; the answering introductions are 7th and lower. |
| starlette 0.52.1: Do I still put request inside the context dict when calling TemplateResponse? | `version-change` | 2 | `sibling-section` | The right article is first, with two other sections of it (`Testing template responses`, `Context processors`); its introduction, which answers, is not in the top ten. |
| tanstack-query v5.0.0: When should I optimistically update the cache in onMutate instead of rendering the mutation variables? | `conceptual` | - | `sibling-section` | The right article holds the first four results; its section `When to use what` is 17th. |
| zod v4.6.7: After switching to zod/mini every issue message just says "Invalid input"; how do I get real messages, in Polish for example? | `cross-page` | 2 | `sibling-section` | The right article is first with its introduction and `Internationalization`; the subsection `Locales` is cut into another chunk. |
| tanstack-query v5.0.0: How do I start fetching data for a child that uses useSuspenseQuery without the parent suspending first? | `how-to` | 7 | `long-chunk` | The answer is the end of a 5,402-character section; eight shorter sections that name `useSuspenseQuery` come first. |
| tanstack-query v5.0.0: How many times does a failing query retry by default, and is it different during SSR? | `identifier-lookup` | 7 | `long-chunk` | The answer is one option in the 8,392-character `useQuery` reference chunk; the retries guide, which gives the default but not the server's, is first. |
| pydantic v1.10.22: Is a field annotated Optional[int] required, and how do I make it required but nullable? | `conceptual` | 2 | `blog-or-changelog` | First: `Required vs. Nullable Cleanup` in the v2 plan blog post, imported with the v1.10 docs. |
| pydantic v1.10.22: Why did my Union[int, str] field turn "1" into an int, and how do I stop that? | `conceptual` | 3 | `blog-or-changelog` | First: the v2 plan blog post; without the blog the section is second. |
| pydantic v2.5.3: Does a TypeError raised inside a validator still turn into a ValidationError? | `version-change` | 2 | `blog-or-changelog` | First: the v2 pre-release blog post's `Changes to Validators`; the migration guide's section is second. |
| pydantic v2.5.3: How do I replace parse_obj_as(List[Item], data) in v2? | `cross-page` | 3 | `blog-or-changelog` | First: the v2 pre-release blog post's `TypeAdapter` note; the migration guide's is third. |
| pydantic v2.5.3: My v1 model uses a __root__ field; what is the v2 way to define a custom root type? | `version-change` | 2 | `blog-or-changelog` | First: the v2 pre-release blog post's migration notes; the migration guide is second. |
| pydantic v2.5.3: What is orm_mode called in Pydantic V2? | `version-change` | 3 | `blog-or-changelog` | Two blog posts on the v2 pre-release repeat the migration guide's `orm_mode` note and outrank it. |
| starlette 0.27.0: Why wrap my SECRET_KEY setting in Secret, and how do I get the real value back? | `conceptual` | 2 | `blog-or-changelog` | First: the 87-character release note `0.9.5`, which names `SECRET_KEY` and `Secret`. |
| starlette 0.52.1: What is the default max_age of SessionMiddleware? | `identifier-lookup` | 2 | `blog-or-changelog` | First: the 98-character release note `0.8.0 > SessionMiddleware`; the reference section is second. |
| tanstack-query v4.36.1: What does networkMode offlineFirst actually do compared to online? | `conceptual` | 2 | `blog-or-changelog` | First: the v4 migration guide's section on the network mode; the guide's own section is second. |
| tanstack-query v4.36.1: What values does refetchOnMount take, and what does always do? | `identifier-lookup` | 2 | `blog-or-changelog` | The first three results are sections of the v3 migration guide; without them the reference is first. |
| zod v4.0.17: How do I validate strings shaped like `${number}px` or `hello, ${string}!` and get that exact type? | `identifier-lookup` | 2 | `blog-or-changelog` | First: the release announcement's `Template literal types`; the reference section is second. |
| zod v4.6.7: Can a record use z.number() as its key schema, and what does it accept? | `conceptual` | 2 | `blog-or-changelog` | First: the changelog's `z.record()` note; the reference section is second. |
| zod v4.6.7: How can I reuse a helper that adds common checks to a schema without breaking the method chain? | `identifier-lookup` | 3 | `blog-or-changelog` | First: a bug-fix note in the 4.6 blog post whose heading holds `checks` and `schema`. |
| zod v4.6.7: How do I give a schema a title and description that show up in the generated JSON Schema? | `cross-page` | 2 | `blog-or-changelog` | First: the release announcement's `JSON Schema conversion`; the reference section is second. |
| zod v4.6.7: Is there a deep partial again, and how is it called now? | `version-change` | 3 | `blog-or-changelog` | First: the 4.0 changelog's `drops .deepPartial()`, which says the opposite of what 4.6.7 does. |
| zod v4.6.7: Will z.compile work on Cloudflare Workers with a strict CSP, and how do I turn off global compilation there? | `conceptual` | 2 | `blog-or-changelog` | First: the blog post that introduced `z.compile`; the reference section is second. |
| electron v30.0.0: How can the user force dark or light mode from my app's settings regardless of the OS? | `how-to` | 2 | `golden-case` | First: `nativeTheme.themeSource` in the API reference, which states the answer; the case lists only the tutorial section. |
<!-- /bench -->

The first table is the fixed list. The next three count the causes by outcome, by question kind
and by project. The fifth splits the whole run by the question's spelling. The last lists every
case.

## What it shows

- **`related-section` (22) and `blog-or-changelog` (16) are rank-1 problems.** In 36 of the 38
  the answer is in the first five results. BM25 cannot tell the section that answers from one that
  mentions the same things: `Failing early with FailFast` against `OnErrorOmit` for "what
  annotation drops invalid items from a list instead of failing the whole list". A reranker or an
  embedding model is what can.
- **Blog posts and changelogs are part of the docs tree.** Pydantic ships its v2 plan as a blog
  post inside the v1.10 docs, and Zod its release posts beside the reference. The 16 cases are
  Pydantic (6), Zod (6), Starlette (2) and TanStack Query (2). In one the changelog says the
  opposite of the version asked: Zod 4.0's `drops .deepPartial()` comes first for a question about
  4.6.7, where it is back.
- **Ranking those pages lower would cost more than it gains.** The `version-change` questions
  are answered by migration guides and release notes. Taking every blog, changelog, release-note
  and migration page out of the tuning part's results loses 12.7 points of recall@5 (89.5% to
  76.9%).
- **`question-words` (14) comes from weighted headings.** A heading counts 20 times as much as
  the text. Electron's `How do I put the results of the spellchecker in my context menu?` is the
  first result for six unrelated `How do I ...` questions, and TanStack Query's `What if I want
  to ...` headings do the same. The search matches every word of the question, as alternatives,
  and leaves none out.
- **`tokenisation` (5) is one rule.** The index keeps `-`, `_` and `.` inside a token, so a
  method written `.safeParse()` is the token `.safeparse`, a word at the end of a sentence keeps
  its full stop, and `38.0.0` is one token. Such a word matches only the identifiers column, at a
  tenth of the text's weight. The heading `deprecates .strict() and .passthrough()` does not match
  `strict` at the heading's weight at all.
- **`vocabulary` (10) is where recall@5 is lost.** Nine of the ten are misses at five, and in
  eight of them the expected section is between rank 13 and rank 100. Nothing lexical finds `AliasPath` from "map a
  field to the first element of a nested list".
- **`long-chunk` (2) and `sibling-section` (3) are about the cut.** TanStack Query's `useQuery`
  reference is one chunk of 8,392 characters, and the answer is one option in it.
- **Near-duplicate pages are not a cause here.** TanStack Query's Vue and Solid pages repeat the
  React pages and appear among the ten chunks of several cases, but in none of the 78 do they keep
  the answer out of the first five. Collapsing them would shorten what is returned, not find more.
- **One golden case is at fault**, the dark-mode question: the API reference's
  `nativeTheme.themeSource`, which comes first, states the answer, and the case lists only the
  tutorial.
- **Code blocks.** In the 110 cases whose first chunk does not answer, the expected section holds
  a code block and the first chunk none in 25, and the reverse in 10.

!!! note "Identifiers against plain language"
    140 of the 267 questions hold an identifier by their spelling (a capital inside a word, an
    underscore, a dotted name, a call, backticks). They are answered a little more often than the
    127 in plain language, within the noise of two groups of this size. The golden set's questions
    were written to be asked as a person would, so few are an identifier alone.

## What one change does

A first check on the **tuning part** only (134 answerable cases), with an in-process copy of the
index that gives every case the rank the app gives it. These are not results: each change is
measured as a grid cell on the held-out part before anything is said of it.

| Change to the search | recall@1 | recall@5 | MRR |
|---|---:|---:|---:|
| none (BM25 at `default`) | 71.6% | 89.5% | 0.793 |
| the question's filler left out of the query | 71.6% | 92.5% | 0.811 |
| tokens without the leading dot or the trailing full stop | 70.9% | 91.8% | 0.795 |
| stemming (FTS5 `porter`) | 67.9% | 94.0% | 0.787 |
| all three | 68.7% | 94.0% | 0.796 |
| the identifiers column at the text's weight | 70.9% | 91.0% | 0.797 |
| the heading at 5 or 10 times the text, not 20 | 70.9% / 71.6% | 89.5% / 90.3% | 0.789 / 0.793 |
| no blog, changelog, release-note or migration page | 64.2% | 76.9% | 0.694 |

The lexical changes find more answers in the first five and none puts more of them first. Stemming
finds the most and puts fewer first.

## What to try, in order

From the counts, by the cases a candidate could move and what it costs:

| Candidate | Cases it could move | Cost |
|---|---|---|
| a reranker over the first results | up to 38 at rank 1 (`related-section`, `blog-or-changelog`), some of the 14 `question-words` | a model at search time; no reindex |
| hybrid search, and how the two halves are fused | the 10 `vocabulary` cases at five, some of the 38 at rank 1 | the corpus embedded once |
| filler left out of the query | 14 | none: the query only |
| tokens without the leading dot and trailing full stop | 5 | a reindex |
| stemming for prose | 5, and it lowers rank 1 on the tuning part | a reindex |
| a lower rank for blog posts and changelogs | 16, and it loses the `version-change` answers | none; ruled out as a path rule |
| near-duplicate results collapsed | 0 for recall; fewer tokens returned | none |
| other heading and path weights | 0 on the tuning part | none |

## What this reading is not

- **Every failure was read, in both parts of the split.** The issue asks for every miss, so the
  candidates above were chosen knowing what fails in the held-out part too. Their settings are
  chosen on the tuning part, and their results published from the held-out part
  ([Golden set](../golden-set.md#tuning-and-held-out-parts)). Only questions written after this
  reading are untouched by it.
- **One reader.** The causes are an agent's judgement. A second reader would move some cases
  between `related-section` and `vocabulary`.
- **One search.** Only BM25 at `default` was read. Hybrid search fails on other cases.
