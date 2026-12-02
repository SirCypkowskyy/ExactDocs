# Every wrong answer

!!! abstract "TL;DR"
    - The 46 `exactdocs` answers of the recorded run that the judge did not count, each with
      one cause and what the answer lacked.
    - How the causes are assigned and what they add up to is on
      [Why the wrong answers are wrong](failures.md).

*Had the text* says what the agent had of the section holding the missing fact, for the cases
whose cause is the golden case: read in full, in its search results only, or never returned.

| # | Model | Version | Question | Grade | Cause | What happened |
|---|---|---|---|---|---|---|
| 1 | `gpt-oss:120b` | electron v45.3.2 | Should I embed a third-party site with an iframe, a webview tag or a WebContentsView? | partially correct | found, not read | answered from the snippets of one search; left out that iframes behave as in browsers and that the view is positioned by the main process |
| 2 | `kimi-k3` | electron v45.3.2 | Should I embed a third-party site with an iframe, a webview tag or a WebContentsView? | partially correct | golden case asks more | `webviewTag: true` |
| 3 | `gpt-oss:120b` | electron v30.0.0 | What do I need on the signing side before autoUpdater can update my Mac app? | partially correct | read, still incomplete | left out Xcode and called notarization optional, after opening the code-signing page |
| 4 | `gpt-oss:120b` | electron v38.0.0 | How do I stop people from running my packaged app as plain Node with ELECTRON_RUN_AS_NODE? | partially correct | golden case asks more | the security checklist's warning (never searched for) and the `process.fork` caveat (read) |
| 5 | `kimi-k3` | electron v38.0.0 | How do I stop people from running my packaged app as plain Node with ELECTRON_RUN_AS_NODE? | partially correct | golden case asks more | the security checklist's warning; everything else stated |
| 6 | `gpt-oss:120b` | electron v38.0.0 | What stdio settings and process name options does utilityProcess.fork take? | partially correct | golden case asks more | `fork` only after the app is ready |
| 7 | `kimi-k3` | electron v38.0.0 | What stdio settings and process name options does utilityProcess.fork take? | partially correct | golden case asks more | `fork` only after the app is ready |
| 8 | `gpt-oss:120b` | electron v38.0.0 | Which names can I pass to app.getPath? | wrong | golden case asks more | what `userData` and `sessionData` point to, and that it throws; the judge also called `assets` invented, which the page lists |
| 9 | `gpt-oss:120b` | electron v38.0.0 | Can I run the main process on Bun instead of Node.js? | wrong | answered though not covered | a search for `Bun` returned nothing; answered "No" from the ESM page |
| 10 | `gpt-oss:120b` | electron v38.0.0 | Are webContents.goBack and canGoBack still the way to navigate history? | partially correct | found, not read | answered from snippets: dated the deprecation to v38 instead of 32 (flagged wrong for the version) |
| 11 | `gpt-oss:120b` | electron v45.3.2 | Our CI installs with npm --ignore-scripts. Does the Electron binary still get downloaded? | partially correct | golden case asks more | `npx install-electron` and `ELECTRON_SKIP_BINARY_DOWNLOAD`; read the whole 134,000-character page for one section |
| 12 | `kimi-k3` | electron v45.3.2 | Our CI installs with npm --ignore-scripts. Does the Electron binary still get downloaded? | wrong | judge | stated all four facts; the judge called `npx install-electron --no` and `ELECTRON_INSTALL_PLATFORM` invented, both are in the pinned docs |
| 13 | `gpt-oss:120b` | pydantic v2.14.3 | In what order do stacked BeforeValidator, WrapValidator and AfterValidator run in Annotated? | partially correct | golden case asks more | decorator validators are added last |
| 14 | `gpt-oss:120b` | pydantic v1.10.22 | How do I make a model immutable and hashable, and will mypy catch assignments? | partially correct | golden case asks more | a dict field can still be changed (the *Faux Immutability* section, first result of its second search) |
| 15 | `gpt-oss:120b` | pydantic v2.5.3 | How do I validate a list of TypedDicts without defining a BaseModel? | partially correct | golden case asks more | `TypeAdapter` also serializes and makes JSON schema |
| 16 | `kimi-k3` | pydantic v2.5.3 | How do I validate a list of TypedDicts without defining a BaseModel? | partially correct | golden case asks more | `TypeAdapter` also serializes and makes JSON schema |
| 17 | `kimi-k3` | pydantic v2.14.3 | Which config keys decide whether input may use the field name, the alias, or both? | partially correct | golden case asks more | `by_alias` and `by_name` per call; the question asks for config keys |
| 18 | `gpt-oss:120b` | pydantic v2.14.3 | Can model_dump output MessagePack directly? | wrong | answered though not covered | `msgpack` returned nothing, `MessagePack` ten unrelated results; answered that `model_dump` cannot |
| 19 | `gpt-oss:120b` | pydantic v2.5.3 | Where did BaseSettings go after upgrading to v2? | partially correct | golden case asks more | `parse_env_var` was removed |
| 20 | `gpt-oss:120b` | starlette 1.10.0 | If the first of several background tasks raises, do the others still run? | no answer | tool error | `ref` `v1.10.0` refused twice (the version is `1.10.0`); since fixed by #605 |
| 21 | `gpt-oss:120b` | starlette 0.52.1 | How do I feed SessionMiddleware a secret key from the environment without it showing up in logs? | partially correct | golden case asks more | the key should be a random string |
| 22 | `kimi-k3` | starlette 0.52.1 | How do I feed SessionMiddleware a secret key from the environment without it showing up in logs? | partially correct | golden case asks more | the key should be a random string |
| 23 | `gpt-oss:120b` | starlette 0.27.0 | How do I restrict an endpoint to admins and hide it with a 404 from everyone else? | partially correct | golden case asks more | the default is 403 |
| 24 | `gpt-oss:120b` | starlette 0.27.0 | In a class-based websocket handler, what hooks can I override and what does the disconnect hook receive? | partially correct | golden case asks more | the `encoding` attribute |
| 25 | `gpt-oss:120b` | starlette 1.10.0 | What status does a client get when its upload is over the RequestBodyLimitMiddleware limit? | partially correct | golden case asks more | `max_body_size`, and what counts toward the limit |
| 26 | `kimi-k3` | starlette 1.10.0 | What status does a client get when its upload is over the RequestBodyLimitMiddleware limit? | partially correct | golden case asks more | `max_body_size` |
| 27 | `gpt-oss:120b` | starlette 0.27.0 | How do I send a 103 Early Hints response? | wrong | answered though not covered | two unrelated results, then none for `103`; answered from memory |
| 28 | `gpt-oss:120b` | starlette 0.52.1 | How do I cap the total request body size for the whole app, uploads included? | wrong | answered though not covered | no such setting; wrote a middleware of its own |
| 29 | `kimi-k3` | starlette 0.52.1 | How do I cap the total request body size for the whole app, uploads included? | wrong | answered though not covered | no such setting; adapted the docs' logging middleware into one |
| 30 | `gpt-oss:120b` | starlette 0.52.1 | Since when can lifespan state be read as request.state["key"]? | partially correct | golden case asks more | `Request` is generic over the state type |
| 31 | `gpt-oss:120b` | starlette 1.10.0 | Which HTTP client library does TestClient need now? | partially correct | golden case asks more | httpx2 came in 1.2.0 (release notes, never returned) and is in `starlette[full]` (read) |
| 32 | `kimi-k3` | starlette 1.10.0 | Which HTTP client library does TestClient need now? | partially correct | golden case asks more | httpx2 came in 1.2.0 (release notes, never returned) |
| 33 | `gpt-oss:120b` | tanstack-query v5.90.3 | Why does my component not re-render when isFetching changes if I never read it? | partially correct | golden case asks more | rest destructuring turns the optimization off |
| 34 | `gpt-oss:120b` | tanstack-query v4.36.1 | How do I refetch only the first page of an infinite query from a QueryClient call? | partially correct | golden case ambiguous | passed `refetchPage` as a second argument: the pinned guide says "the 2nd argument (`queryFilters`)", the reference page shows the first |
| 35 | `gpt-oss:120b` | tanstack-query v5.0.0 | How do I show a just-submitted todo greyed out in the list while the mutation runs, without touching the cache? | partially correct | golden case asks more | `variables` are kept when the mutation errors |
| 36 | `gpt-oss:120b` | tanstack-query v4.36.1 | How can I register a default queryFn for every query under the posts key? | partially correct | golden case asks more | the first matching defaults win; register the least generic key first |
| 37 | `gpt-oss:120b` | tanstack-query v4.36.1 | Which npm package do I install for React Query v4, and where are the devtools now? | partially correct | golden case asks more | the codemod only changes imports |
| 38 | `gpt-oss:120b` | zod v4.0.17 | Now that zod@4.0.0 is out, what peer dependency range should my library declare, and how do I tell Zod 3 and Zod 4 schemas apart at runtime? | partially correct | found, not read | answered from snippets: imported both versions from `zod` instead of the subpaths |
| 39 | `gpt-oss:120b` | zod v4.6.7 | How do I give a schema a title and description that show up in the generated JSON Schema? | partially correct | golden case asks more | metadata wins over generated keywords; answered from snippets |
| 40 | `gpt-oss:120b` | zod v3.23.8 | How do I accept only IPv4 addresses in a string field? | partially correct | golden case asks more | `.ip()` takes both versions by default |
| 41 | `gpt-oss:120b` | zod v4.6.7 | How do I get a compile error when my schema drifts from an existing TypeScript type, including extra keys? | partially correct | golden case asks more | `satisfies z.ZodType<T>` misses extra keys |
| 42 | `gpt-oss:120b` | zod v4.0.17 | How do I validate strings shaped like `${number}px` or `hello, ${string}!` and get that exact type? | partially correct | golden case asks more | which types a part may have |
| 43 | `gpt-oss:120b` | zod v4.0.17 | Which function parses env-style strings like "yes", "off" or "enabled" into booleans? | partially correct | golden case asks more | the `invalid_value` issue and the custom lists |
| 44 | `gpt-oss:120b` | zod v4.0.17 | How do I define a two-way schema so I can decode an ISO string into a Date and .encode() it back? | wrong | answered though not covered | 15 searches, four of them for `encode(` with no result; invented `.encode` (flagged wrong for the version) |
| 45 | `gpt-oss:120b` | zod v4.0.17 | An error map passed to .parse() no longer overrides the message set on my schema; is that intended? | partially correct | judge | "no longer overrides" states what Zod 3 did; the judge wanted it said outright |
| 46 | `gpt-oss:120b` | zod v4.6.7 | Is there a deep partial again, and how is it called now? | partially correct | golden case asks more | what it recurses through and what it returns; answered from snippets |
