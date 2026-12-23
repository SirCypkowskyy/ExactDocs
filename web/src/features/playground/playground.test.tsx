import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Suspense } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { messagesFor } from "@/shared/lib/i18n";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { PlaygroundPage } from "./index";
import { messages } from "./messages";
import {
  fallbackSentence,
  librariesRanked,
  rankLabels,
  searchableLibraries,
} from "./model/playground";

const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

const LOGO = "0123456789abcdef";

const summary = (id: string, default_version: string | null = "v1") => ({
  id,
  title: id,
  description: "",
  default_version,
  logo: id === "/acme/payments" ? LOGO : null,
});

const hit = (library: string, over: Record<string, unknown> = {}) => ({
  chunk_id: `c-${library}`,
  article_path: "docs/retry.md",
  heading_path: ["Guide", "Retry policy"],
  anchor: "retry-policy",
  position: 0,
  total: 1,
  prev_chunk_id: null,
  next_chunk_id: null,
  commit_sha: SHA,
  source_url: null,
  tags: [],
  score: 0.5,
  snippet: "RetryPolicy decides how often a failed call runs again.",
  highlights: [],
  justification: null,
  explored_path: [],
  library,
  version: "v1",
  bm25_rank: null,
  vector_rank: null,
  ...over,
});

/** A search's results; `fallback`: BM25 answered instead of `hybrid`, for that reason. */
const result = (mode: string, hits: unknown[], fallback?: string) => ({
  notice: "",
  retrieval: {
    mode,
    source: "call",
    steps: [{ step: "full_text" }],
    ...(fallback ? { wanted: "hybrid", fallback_reason: fallback } : {}),
  },
  coverage: { candidates: hits.length, reranked: 0, complete: true },
  libraries_searched: 2,
  libraries_omitted: 0,
  libraries_without_vectors: [],
  libraries: [],
  results: hits,
});

interface Agent {
  availability: Record<string, unknown>;
  stream: () => Response;
}

const failure = () =>
  Response.json({ error: "internal_error", detail: "boom", fields: [] }, { status: 500 });

/** The browser's own words for a request that got no answer. */
const offline = (): never => {
  throw new TypeError("Failed to fetch");
};

function serve(answer: (url: URL) => Response, agent?: Agent) {
  const fetchMock = vi.fn(async (input: string) => {
    const url = new URL(input, "http://localhost");
    if (url.pathname.endsWith("/v1/libraries")) {
      return Response.json({
        libraries: [summary("/acme/payments"), summary("/acme/billing"), summary("/x/empty", null)],
        next_cursor: null,
      });
    }
    if (url.pathname.endsWith("/v1/search")) return answer(url);
    if (agent && url.pathname.endsWith("/v1/answer")) return Response.json(agent.availability);
    if (agent && url.pathname.endsWith("/v1/answer/stream")) return agent.stream();
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <Suspense fallback="loading">
        <TestRouter
          pages={{ "/": PlaygroundPage, "/libraries/$owner/$repo": () => <p>Reader</p> }}
        />
      </Suspense>
    </QueryClientProvider>,
  );
  return queryClient;
}

/** Types a query and runs it in the mode the page opens with. */
async function search(user: ReturnType<typeof userEvent.setup>, q: string) {
  await user.type(await screen.findByLabelText("Query"), q);
  await user.click(screen.getByRole("button", { name: "Search" }));
}

/** Picks libraries in the Libraries combobox, then closes it. */
async function choose(user: ReturnType<typeof userEvent.setup>, ...ids: string[]) {
  await user.click(await screen.findByRole("button", { name: /^(Libraries|Biblioteki)/ }));
  for (const id of ids) await user.click(await screen.findByRole("option", { name: id }));
  await user.keyboard("{Escape}");
}

const searches = (fetchMock: ReturnType<typeof serve>) =>
  fetchMock.mock.calls
    .map(([input]) => new URL(input, "http://localhost"))
    .filter((u) => u.pathname.endsWith("/v1/search"));

// The picker's Recent group lives in this browser; each test starts without one.
beforeEach(() => localStorage.removeItem("exactdocs-recent-libraries"));

describe("search playground", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("names the tab and puts focus on its heading when it opens", async () => {
    serve(() => Response.json(result("hybrid", [])));
    renderPage();
    const heading = await screen.findByRole("heading", { level: 1, name: "Search playground" });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(document.title).toBe("Search playground - ExactDocs");
  });

  it("searches the chosen libraries in the chosen mode and shows each result's ranks", async () => {
    const fetchMock = serve((url) =>
      Response.json(
        result(url.searchParams.get("mode") ?? "bm25", [
          hit("/acme/payments", { bm25_rank: 1, vector_rank: 3 }),
          hit("/acme/billing", { vector_rank: 1 }),
        ]),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: "Libraries All libraries" }));
    expect(await screen.findByRole("option", { name: "/acme/billing" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "/x/empty" })).not.toBeInTheDocument();
    await user.keyboard("{Escape}");
    await choose(user, "/acme/payments", "/acme/billing");
    expect(screen.getByRole("button", { name: "Libraries 2 libraries chosen" })).toBeVisible();
    await user.type(screen.getByLabelText("Query"), "retry failed calls");
    await user.click(screen.getByRole("button", { name: "Search" }));

    const list = await screen.findByRole("list", { name: "Hybrid (BM25 + vectors) results" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0] as HTMLElement).getByText("BM25 #1")).toBeInTheDocument();
    expect(within(items[0] as HTMLElement).getByText("vector #3")).toBeInTheDocument();
    expect(within(items[1] as HTMLElement).getByText("vector #1")).toBeInTheDocument();
    expect(within(items[0] as HTMLElement).getByRole("link")).toHaveAttribute(
      "href",
      "/libraries/acme/payments?version=v1&path=docs%2Fretry.md#retry-policy",
    );
    const [sent] = searches(fetchMock);
    expect(sent?.searchParams.get("mode")).toBe("hybrid");
    expect(sent?.searchParams.get("library")).toBe("/acme/payments,/acme/billing");
    expect(sent?.searchParams.get("q")).toBe("retry failed calls");
  });

  it("shows each library's logo in the picker and on its results, from the list it loaded", async () => {
    const fetchMock = serve(() =>
      Response.json(result("hybrid", [hit("/acme/payments"), hit("/acme/billing")])),
    );
    const user = userEvent.setup();
    renderPage();
    const src = `/api/v1/libraries/acme/payments/logo?v=${LOGO}`;
    await user.click(await screen.findByRole("button", { name: "Libraries All libraries" }));
    const payments = await screen.findByRole("option", { name: "/acme/payments" });
    expect(payments.querySelector("img")).toHaveAttribute("src", src);
    expect(screen.getByRole("option", { name: "/acme/billing" }).querySelector("img")).toBeNull();
    await user.keyboard("{Escape}");
    await user.type(screen.getByLabelText("Query"), "retry");
    await user.click(screen.getByRole("button", { name: "Search" }));
    const list = await screen.findByRole("list", { name: "Hybrid (BM25 + vectors) results" });
    const [first, second] = within(list).getAllByRole("listitem");
    expect(first?.querySelector("img")).toHaveAttribute("src", src);
    expect(second?.querySelector("img")).toBeNull();
    // The logos come with the list: the browser asks for the images, the page for nothing else.
    expect(fetchMock.mock.calls.filter(([u]) => String(u).includes("/logo"))).toHaveLength(0);
  });

  it("counts only the chosen libraries in the summary, not every library counted (#479)", async () => {
    // The API counts every readable library's matches (`libraries_searched: 2`) even when one
    // library is chosen; the results come from the chosen one only.
    const fetchMock = serve((url) =>
      Response.json(
        result(url.searchParams.get("mode") ?? "bm25", [
          hit("/acme/payments", { bm25_rank: 1 }),
          hit("/acme/payments", { chunk_id: "c-2", bm25_rank: 2 }),
        ]),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    await choose(user, "/acme/payments");
    await user.type(screen.getByLabelText("Query"), "how do I retry failed calls");
    await user.click(screen.getByLabelText("Compare two modes side by side"));
    await user.click(screen.getByRole("button", { name: "Search" }));

    const summaries = await screen.findAllByText(/2 results from/);
    expect(summaries).toHaveLength(2);
    for (const line of summaries) expect(line).toHaveTextContent(/2 results from 1 library$/);
    const sent = searches(fetchMock);
    expect(sent.map((u) => u.searchParams.get("library"))).toEqual([
      "/acme/payments",
      "/acme/payments",
    ]);
  });

  it("counts every library searched when none is chosen", async () => {
    serve(() => Response.json(result("hybrid", [hit("/acme/payments")])));
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Query"), "retry");
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText(/1 result from/)).toHaveTextContent(
      /1 result from 2 libraries$/,
    );
  });

  it("compares two modes side by side for the same query, over all libraries", async () => {
    const fetchMock = serve((url) =>
      Response.json(result(url.searchParams.get("mode") ?? "bm25", [hit("/acme/payments")])),
    );
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Query"), "retry");
    await user.click(screen.getByLabelText("Compare two modes side by side"));
    await user.selectOptions(screen.getByLabelText("Mode"), "vector");
    expect(screen.getByLabelText("Mode")).toHaveAccessibleDescription(/Never a default/);
    expect(screen.getByLabelText("Compare with")).toHaveAccessibleDescription(/off by default/);
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(
      await screen.findByRole("list", { name: "Vector (embeddings) results" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("list", { name: "BM25 (keywords) results" }),
    ).toBeInTheDocument();
    const sent = searches(fetchMock);
    expect(sent.map((u) => u.searchParams.get("mode")).sort()).toEqual(["bm25", "vector"]);
    expect(sent.every((u) => !u.searchParams.has("library"))).toBe(true);
  });

  it("says why a mode is unavailable, and why BM25 answered instead", async () => {
    serve((url) =>
      url.searchParams.get("mode") === "vector"
        ? Response.json(
            {
              error: "mode_unavailable",
              detail: "the mode 'vector' needs the embedding role, not configured",
              fields: [],
              close_matches: [],
              library_id: null,
            },
            { status: 422 },
          )
        : Response.json(
            result("bm25", [hit("/acme/payments", { bm25_rank: 1 })], "embedding_in_progress"),
          ),
    );
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Query"), "retry");
    await user.click(screen.getByLabelText("Compare two modes side by side"));
    await user.selectOptions(screen.getByLabelText("Mode"), "vector");
    await user.selectOptions(screen.getByLabelText("Compare with"), "hybrid");
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Unavailable: .*embedding role/);
    expect(await screen.findByText(/BM25 answered instead/)).toBeInTheDocument();
    expect(screen.getByText(/How this search ran/)).toHaveTextContent(
      "How this search ran: bm25 instead of hybrid (embedding_in_progress) · the mode this search asked for · full-text",
    );
  });
});

describe("a search that brings nothing back", () => {
  afterEach(() => {
    resetPreferences();
    vi.unstubAllGlobals();
  });

  it("says why it failed and runs again on another try", async () => {
    let down = true;
    serve(() => (down ? failure() : Response.json(result("hybrid", [hit("/acme/payments")]))));
    const user = userEvent.setup();
    renderPage();
    await search(user, "retry");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The search failed. The server failed to answer (error 500).");
    down = false;
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("list", { name: /^Hybrid .* results$/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("says in Polish that the server did not answer", async () => {
    setPreferences({ language: "pl" });
    serve(offline);
    const user = userEvent.setup();
    renderPage();
    await user.type(await screen.findByLabelText("Zapytanie"), "retry");
    await user.click(screen.getByRole("button", { name: "Szukaj" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Wyszukiwanie nie powiodło się. ExactDocs nie odpowiada.",
    );
  });

  it("keeps the results when a refresh fails", async () => {
    let down = false;
    serve(() => (down ? failure() : Response.json(result("hybrid", [hit("/acme/payments")]))));
    const user = userEvent.setup();
    const client = renderPage();
    await search(user, "retry");
    await screen.findByRole("list", { name: /^Hybrid .* results$/ });
    down = true;
    await act(async () => {
      await client.refetchQueries();
      // The page hears of the failure a tick later.
      await new Promise((done) => setTimeout(done));
    });
    expect(screen.getByRole("list", { name: /^Hybrid .* results$/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("names the query and the library searched, and searches every library from there", async () => {
    const fetchMock = serve(() => Response.json(result("hybrid", [])));
    const user = userEvent.setup();
    renderPage();
    await choose(user, "/acme/payments");
    await search(user, "retry");
    expect(await screen.findByText("No results for “retry”")).toBeInTheDocument();
    expect(screen.getByText(/^Searched only \/acme\/payments\./)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Search every library" }));
    expect(await screen.findByText("Searched all 2 libraries. Try other words.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Search every library" })).toBeNull();
    expect(searches(fetchMock).at(-1)?.searchParams.has("library")).toBe(false);
  });

  it("counts the libraries searched in Polish", () => {
    const t = messagesFor(messages, "pl").results;
    expect([1, 3, 5, 22].map(t.noneInAll)).toEqual([
      "Przeszukano jedyną bibliotekę. Spróbuj innych słów.",
      "Przeszukano wszystkie 3 biblioteki. Spróbuj innych słów.",
      "Przeszukano wszystkie 5 bibliotek. Spróbuj innych słów.",
      "Przeszukano wszystkie 22 biblioteki. Spróbuj innych słów.",
    ]);
  });

  it("says there is nothing to search yet when there is no library", async () => {
    serve(() => Response.json({ ...result("bm25", []), libraries_searched: 0 }));
    const user = userEvent.setup();
    renderPage();
    await search(user, "retry");
    expect(await screen.findByText("No libraries to search yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Libraries" })).toHaveAttribute("href", "/");
  });
});

const events = (...parts: [string, unknown][]) =>
  new Response(
    new ReadableStream({
      start(controller) {
        const encoder = new TextEncoder();
        for (const [name, data] of parts) {
          controller.enqueue(
            encoder.encode(`event: ${name}
data: ${JSON.stringify(data)}

`),
          );
        }
        controller.close();
      },
    }),
    { headers: { "Content-Type": "text/event-stream" } },
  );

const usage = {
  requests: 2,
  input_tokens: 1200,
  output_tokens: 80,
  tool_calls: 3,
  max_tool_calls: 20,
  cost_usd: 0.0123,
};

const source = {
  library: "/acme/payments",
  version: "v1",
  commit_sha: SHA,
  chunk_id: "c-1",
  article_path: "docs/retry.md",
  heading_path: ["Guide", "Retry policy"],
  anchor: "retry-policy",
  source_url: null,
  quote: "RetryPolicy decides how often a failed call runs again.",
  reason: "It defines the policy.",
};

const answered = (over: Record<string, unknown> = {}) => ({
  notice: "",
  answer: "Use RetryPolicy.",
  sources: [source],
  libraries: [],
  libraries_without_ai: [],
  libraries_omitted: 0,
  fallback_reason: null,
  usage,
  ...over,
});

describe("agent answer in the playground", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the agent disabled with the reason when no llm role is configured", async () => {
    serve(() => Response.json(result("bm25", [])), {
      availability: { available: false, reason: "no llm role is configured", max_tool_calls: 20 },
      stream: () => events(),
    });
    renderPage();

    const option = await screen.findByRole("option", { name: "Agent answer (unavailable)" });
    expect(option).toBeDisabled();
    expect(screen.getByText(/no llm role is configured/)).toBeInTheDocument();
  });

  it("asks the agent over the chosen libraries and shows progress, answer, sources and spend", async () => {
    const fetchMock = serve(() => Response.json(result("bm25", [])), {
      availability: { available: true, reason: null, max_tool_calls: 20 },
      stream: () =>
        events(
          ["progress", { tool_calls: 1, max_tool_calls: 20 }],
          ["progress", { tool_calls: 3, max_tool_calls: 20 }],
          ["answer", answered()],
        ),
    });
    const user = userEvent.setup();
    renderPage();

    await choose(user, "/acme/payments");
    await user.type(screen.getByLabelText("Query"), "retry failed calls");
    await user.selectOptions(
      screen.getByLabelText("Mode"),
      await screen.findByRole("option", { name: "Agent answer (an LLM reads and answers)" }),
    );
    await user.click(screen.getByRole("button", { name: "Ask the agent" }));

    expect(await screen.findByText("Use RetryPolicy.")).toBeInTheDocument();
    expect(screen.getByText(/3 of 20 tool calls/)).toBeInTheDocument();
    expect(screen.getByText("1,200 in / 80 out tokens", { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/\$0\.0123/)).toBeInTheDocument();
    const sources = screen.getByRole("list", { name: "Sources" });
    expect(within(sources).getByRole("link")).toHaveAttribute(
      "href",
      "/libraries/acme/payments?version=v1&path=docs%2Fretry.md#retry-policy",
    );
    expect(within(sources).getByText(/RetryPolicy decides/)).toBeInTheDocument();
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit | undefined][];
    const call = calls.find(([input]) => input.endsWith("/v1/answer/stream"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({
      question: "retry failed calls",
      libraries: ["/acme/payments"],
    });
  });

  it("says why the agent did not answer, with what it read", async () => {
    serve(() => Response.json(result("bm25", [])), {
      availability: { available: true, reason: null, max_tool_calls: 20 },
      stream: () =>
        events(["answer", answered({ answer: "", fallback_reason: "agent_limit_reached" })]),
    });
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Query"), "retry");
    await user.selectOptions(
      screen.getByLabelText("Mode"),
      await screen.findByRole("option", { name: "Agent answer (an LLM reads and answers)" }),
    );
    await user.click(screen.getByRole("button", { name: "Ask the agent" }));

    expect(await screen.findByText(/No answer: .*tool calls or time/)).toBeInTheDocument();
    expect(screen.getByText("Read before it stopped")).toBeInTheDocument();
  });

  it("shows an error event", async () => {
    serve(() => Response.json(result("bm25", [])), {
      availability: { available: true, reason: null, max_tool_calls: 20 },
      stream: () => events(["error", { error: "version_not_indexed", detail: "no such library" }]),
    });
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Query"), "retry");
    await user.selectOptions(
      screen.getByLabelText("Mode"),
      await screen.findByRole("option", { name: "Agent answer (an LLM reads and answers)" }),
    );
    await user.click(screen.getByRole("button", { name: "Ask the agent" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("no such library");
  });

  /** Asks the agent "retry" over every library. */
  async function ask(user: ReturnType<typeof userEvent.setup>) {
    await user.type(await screen.findByLabelText("Query"), "retry");
    const option = await screen.findByRole("option", { name: /^Agent answer \(an LLM/ });
    await user.selectOptions(screen.getByLabelText("Mode"), option);
    await user.click(screen.getByRole("button", { name: "Ask the agent" }));
  }

  it.each([
    ["before it answers", offline],
    [
      "in the middle of the answer",
      () =>
        new Response(
          new ReadableStream({ start: (c) => c.error(new TypeError("network error")) }),
          { headers: { "Content-Type": "text/event-stream" } },
        ),
    ],
  ])("says the server went away %s, and asks again on another try", async (_, drop) => {
    let down = true;
    serve(() => Response.json(result("bm25", [])), {
      availability: { available: true, reason: null, max_tool_calls: 20 },
      stream: () => (down ? drop() : events(["answer", answered()])),
    });
    const user = userEvent.setup();
    renderPage();
    await ask(user);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The agent failed. ExactDocs didn't answer.");
    down = false;
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Use RetryPolicy.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("says why the agent is not offered when that could not be checked", async () => {
    serve(() => Response.json(result("bm25", [])));
    renderPage();
    expect(
      await screen.findByRole("option", { name: "Agent answer (unavailable)" }),
    ).toBeDisabled();
    expect(screen.getByLabelText("Mode")).toHaveAccessibleDescription(
      /Agent answer is unavailable: couldn't check whether it can run\. The server failed/,
    );
  });
});

describe("playground model", () => {
  it("names the ranks a result holds", () => {
    expect(rankLabels({ bm25_rank: 2, vector_rank: null })).toEqual(["BM25 #2"]);
    expect(rankLabels({ bm25_rank: null, vector_rank: 1 })).toEqual(["vector #1"]);
    expect(rankLabels({ bm25_rank: null, vector_rank: null })).toEqual([]);
  });

  it("offers only libraries with a default version, by ID", () => {
    const libraries = [summary("/b/b"), summary("/a/a"), summary("/c/c", null)];
    expect(searchableLibraries(libraries as never)).toEqual(["/a/a", "/b/b"]);
  });

  it("counts the chosen libraries as ranked, or every one searched when none is chosen", () => {
    const counted = { libraries_searched: 2 };
    expect(librariesRanked(["/acme/payments"], counted)).toBe(1);
    expect(librariesRanked(["/acme/payments", "/ACME/Payments"], counted)).toBe(1);
    expect(librariesRanked([], counted)).toBe(2);
  });

  it("explains a fallback in a sentence", () => {
    expect(fallbackSentence("embedding_unavailable")).toMatch(/embedding model failed/);
  });
});

describe("playground in Polish", () => {
  beforeEach(() => setPreferences({ language: "pl" }));
  afterEach(() => {
    resetPreferences();
    vi.unstubAllGlobals();
  });

  it("labels the form, the results and the fallback in Polish", async () => {
    serve((url) =>
      Response.json(
        result(
          url.searchParams.get("mode") ?? "bm25",
          [
            hit("/acme/payments", { bm25_rank: 1, vector_rank: 3 }),
            hit("/acme/payments", { chunk_id: "c-2", bm25_rank: 2 }),
          ],
          "embedding_in_progress",
        ),
      ),
    );
    const user = userEvent.setup();
    renderPage();

    expect(
      await screen.findByRole("heading", { level: 1, name: "Piaskownica wyszukiwania" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Biblioteki Wszystkie biblioteki" }),
    ).toBeInTheDocument();
    await choose(user, "/acme/payments");
    await user.type(screen.getByLabelText("Zapytanie"), "retry");
    expect(screen.getByLabelText("Tryb")).toHaveValue("hybrid");
    expect(screen.getByLabelText("Porównaj dwa tryby obok siebie")).not.toBeChecked();
    await user.click(screen.getByRole("button", { name: "Szukaj" }));

    const list = await screen.findByRole("list", { name: "Wyniki: Hybrydowe (BM25 + wektory)" });
    const [first] = within(list).getAllByRole("listitem");
    expect(within(first as HTMLElement).getByText("wektorowe #3")).toBeInTheDocument();
    expect(within(first as HTMLElement).getByText("punktacja 0,5000")).toBeInTheDocument();
    expect(screen.getByText(/2 wyniki z/)).toHaveTextContent(
      /^Odpowiedział tryb hybrid · 2 wyniki z 1 biblioteki$/,
    );
    expect(
      screen.getByText(/Zamiast tego odpowiedział BM25: Żadna z wybranych bibliotek/),
    ).toBeInTheDocument();
  });

  it("shows the agent's progress, answer and spend in Polish", async () => {
    serve(() => Response.json(result("bm25", [])), {
      availability: { available: true, reason: null, max_tool_calls: 20 },
      stream: () => events(["answer", answered()]),
    });
    const user = userEvent.setup();
    renderPage();

    await user.type(await screen.findByLabelText("Zapytanie"), "retry");
    await user.selectOptions(
      screen.getByLabelText("Tryb"),
      await screen.findByRole("option", { name: "Odpowiedź agenta (LLM czyta i odpowiada)" }),
    );
    expect(screen.getByText(/LLM przeszukuje i czyta wybrane biblioteki/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zapytaj agenta" }));

    expect(await screen.findByText("Use RetryPolicy.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Odpowiedź agenta" })).toBeInTheDocument();
    expect(
      screen.getByText(
        /^3 z 20 wywołań narzędzi · 2 żądania do modelu, tokeny: 1200 wejściowe \/ 80 wyjściowe, 0,0123\sUSD$/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Źródła" })).toBeInTheDocument();
  });
});
