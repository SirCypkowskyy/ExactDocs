# What other documentation tools return

!!! abstract "TL;DR"
    - Read from public documentation and source on 2 December 2026. Nothing was run against
      any of these services, and no measured number of theirs is on this page.
    - Every tool surveyed hands the model plain text. ExactDocs is the only one whose search
      result is JSON.
    - Three return the answering text from the search itself (Context7, Grounded Docs, GitMCP).
      Two return pointers and need a second call, as ExactDocs does (Ref, Docfork).
    - They show 2 to 6 tools. ExactDocs shows 11.
    - Their server instructions say when to use the server. ExactDocs' say how to call each
      tool.
    - Context7 removed its `tokens` argument and ranks on the server. Docfork still has one.

## The tools

| Tool | Tools shown | Result format | What one search result holds | Size control | Version | Nothing found |
|---|---|---|---|---|---|---|
| ExactDocs | 11 | JSON (structured content) | a snippet of about 140 characters and a chunk ID | `limit` (default 5, 3 after a reranker) | exact `ref`, or the default version | an empty list |
| [Context7](https://github.com/upstash/context7) | 2 (6 more opt-in) | text | whole snippets with their code | none the model sets | `version` argument or an ID suffix; serves the closest it has and says which | a text telling the model to resolve the library again |
| [Grounded Docs](https://github.com/arabold/docs-mcp-server) | 6 read-only, 12 in all | text | the match with its parent, one sibling before, two after, up to three children | `limit` (default 5); `read_page` `maxChars` 30,000 | exact, older-or-equal, or an X-range (`5.x`) | "Try to use a different or more general query" |
| [Ref](https://github.com/ref-tools/ref-tools-mcp) | 2 | text | an overview line and a URL | none; a read is trimmed on the server (its README says to about 5,000 tokens) | none; in the query text | "No results found" |
| [Docfork](https://github.com/docfork/docfork) | 2 | text | a title (75 characters), a description (130) and a URL | `tokens`: `dynamic` or 100 to 10,000 | none as an argument | nothing special; the description says what to try |
| [DeepWiki](https://docs.devin.ai/work-with-devin/deepwiki-mcp) | 3 | not documented | not documented | not documented | none documented | not documented |
| [GitMCP](https://github.com/idosal/git-mcp) | 4 or 5 | Markdown text | chunk texts per file, up to 12 results; a fetch returns the whole file | none | default branch only | the whole documentation, with a line saying the search missed |

Sources, at the commits read: Context7
[`packages/mcp/src/index.ts`](https://github.com/upstash/context7/blob/41dfa8dd375c206810eefdfd5e06f235a729de19/packages/mcp/src/index.ts);
Grounded Docs
[`src/mcp/mcpServer.ts`](https://github.com/arabold/docs-mcp-server/blob/1c4eb115de9b5723dbc6a167a294f645f610bfd6/src/mcp/mcpServer.ts)
and
[`MarkdownAssemblyStrategy.ts`](https://github.com/arabold/docs-mcp-server/blob/1c4eb115de9b5723dbc6a167a294f645f610bfd6/src/store/assembly/strategies/MarkdownAssemblyStrategy.ts);
Ref
[`index.ts`](https://github.com/ref-tools/ref-tools-mcp/blob/b60808ad826a330a33005157290094fa64b81059/index.ts);
Docfork
[`packages/mcp/src/index.ts`](https://github.com/docfork/docfork/blob/3cb4ba2a354951d5093420f11517ef8a81e42610/packages/mcp/src/index.ts);
GitMCP
[`commonTools.ts`](https://github.com/idosal/git-mcp/blob/c487a29895dcfcb5b672247e646426a56e2051c1/src/api/tools/commonTools.ts).
The hosted servers' live tool lists were not read and may differ from the repositories.

## What stands out

### The search result is the answer, or a pointer

- Grounded Docs assembles context around each match, so an agent often answers from one
  search. On the recorded run its agents answered two questions in three without reading a
  page ([Why the wrong answers are wrong](failures.md#against-grounded-docs-question-by-question)).
- Ref and Docfork return pointers and say so: Docfork's result ends "Use fetch_doc on any URL
  above for full content", and its description tells the agent to stop searching after two
  tries and fetch.
- ExactDocs returns pointers and does not say so in the result.

### Token budgets

- Context7's history, from its repository: a `tokens` argument with a default of 5,000, then
  10,000, then a 1,000 minimum; replaced by `page` in November 2025; and in its 2.0 server
  (December 2025) no size argument at all: "Smart snippet selection with relevance-based
  ranking", and "Do not call this tool more than 3 times per question" in the description.
- Docfork keeps `tokens`, described as "Result detail level. Omit for automatic sizing."
- Anthropic's guidance suggests an enum the agent can reason about (`concise` or `detailed`)
  with sensible defaults, and truncation that tells the agent what to do next
  ([Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)).

So the shapes measured here use a fixed budget on the server, with `detail` as an option, not
a number the model picks.

### Instructions and descriptions

- Context7's instructions say when: use it for any library question "even when you think you
  know the answer", prefer it over web search, and what it is not for.
- Grounded Docs': "When a question depends on a library's API or behavior, search here before
  answering from memory."
- ExactDocs' instructions list the tools and how refs are read. They do not say when to
  search.
- Query advice is in the descriptions: Context7 and Docfork each give a good and a bad query
  ("server-side rendering with App Router", not "rendering").

### What Claude Code does with them

From [Claude Code's MCP documentation](https://code.claude.com/docs/en/mcp):

- Tool search is on by default: "Only tool names and server instructions load at session
  start." A tool's description is read only when the tool is found.
- Server instructions and the description of a tool that loads upfront are cut at 4,096
  characters; a description loaded through tool search at 16,384. "Put critical details near
  the start."
- A tool or a server can ask to load upfront (`anthropic/alwaysLoad`).
- A result over 10,000 tokens shows a warning, the default limit is 25,000, and text over
  50,000 characters is written to a file unless the tool sets `anthropic/maxResultSizeChars`.

Two things follow for ExactDocs:

- In Claude Code the instructions are the only text of ours the model has when it decides
  whether to look anything up. The agent benchmark hands the model every tool and tells it to
  use them, so it cannot measure that decision.
- A long description costs a Claude Code session nothing until the tool is loaded. In the
  benchmark's harness all 11 descriptions ride on every request. Shorter descriptions help
  one and not the other, and one controlled study found fuller descriptions raise task
  success by a median of 5.85 points at 67% more steps
  ([arXiv 2602.14878](https://arxiv.org/abs/2602.14878)).

### Structured content

- The MCP specification asks a tool that returns structured content to also return it as
  text ([tools](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)).
- Which of the two a model sees depends on the client. pydantic-ai, which runs the benchmark's
  agents, hands over the structured content. Anthropic's Agent SDK documentation says the
  same of its own tools: with `structuredContent` set, "the text blocks in `content` don't
  reach Claude" ([custom tools](https://code.claude.com/docs/en/agent-sdk/custom-tools)).
- So for `search_docs` the JSON is what the model reads: null fields, highlight offsets, a
  commit SHA per result.

## Not surveyed

DeepWiki's parameters and results are not in its public documentation. Docfork's hosted
documentation could not be read (its source was). What each service returns in practice, and
how large it is, would take a benchmark, which the terms of some of them do not allow without
permission ([Context7](../../evals/context7.md#terms-of-service)).
