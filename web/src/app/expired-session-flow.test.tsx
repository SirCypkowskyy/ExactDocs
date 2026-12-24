import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "./query-client";
import { createAppRouter } from "./router";

const SHA = "2af418f7206a048fd5c2c0b4f06330b0dd48b0ff";
const signedIn = {
  state: "signed_in",
  account: { id: "1", username: "ada", role: "admin", has_password: true },
};
const library = {
  id: "/acme/payments",
  title: "Acme Payments",
  description: "",
  source_url: "https://github.com/acme/payments.git",
  host: "github",
  default_branch: "main",
  settings: {},
  versions: [
    {
      ref: "v1.4.0",
      kind: "tag",
      commit_sha: SHA,
      imported_at: "2026-11-01T10:00:00Z",
      is_default: true,
    },
  ],
  default_version: "v1.4.0",
};
const article = {
  path: "docs/retries.md",
  title: "Retries",
  tags: [],
  tag_origins: [],
  manual_tags: [],
  size: 10,
  library: "/acme/payments",
  ref: "v1.4.0",
  commit_sha: SHA,
  manifest_id: "m",
  front_matter: {},
  source_url: null,
  content: "# Retries\n\nWait before you try again.",
};
const hit = {
  chunk_id: "c1",
  article_path: "docs/retries.md",
  heading_path: ["Retries"],
  anchor: "retries",
  position: 1,
  total: 1,
  prev_chunk_id: null,
  next_chunk_id: null,
  commit_sha: SHA,
  source_url: null,
  tags: [],
  score: 1,
  snippet: "Set retry_policy to control backoff.",
  highlights: [{ start: 4, end: 16 }],
};
const job = {
  id: "1",
  kind: "import",
  library: "/acme/payments",
  version: "v1.4.0",
  state: "running",
  done: 1,
  total: 2,
  problems: [],
  error: null,
  error_code: null,
  origin: "manual",
  created_at: "2026-11-01T10:00:00Z",
  started_at: "2026-11-01T10:00:00Z",
  finished_at: null,
  cancelled_by: null,
  cancelled_at: null,
  cancellable: false,
};
const answers: [suffix: string, body: unknown][] = [
  ["/articles", { articles: [], next_cursor: null }],
  ["/tags", { tags: [], truncated: false }],
  ["/article", article],
  [
    "/search",
    {
      notice: "",
      library: "/acme/payments",
      version: "v1.4.0",
      commit_sha: SHA,
      retrieval: { mode: "bm25", source: "default", steps: [{ step: "full_text" }] },
      coverage: { candidates: 1, reranked: 0, complete: true },
      results: [hit],
    },
  ],
  ["/libraries/acme/payments", library],
  ["/libraries", { libraries: [], next_cursor: null, total: 0 }],
  ["/jobs/latest", { jobs: [] }],
  ["/jobs", { jobs: [job], next_cursor: null, total: 1 }],
  ["/tokens", { tokens: [], next_cursor: null, total: 0 }],
];

/**
 * The app at `path`, with the client the browser gets. `end` ends the session on the server, which
 * then refuses every request that needs one.
 */
function mount(path: string) {
  let ended = false;
  let checks = 0;
  const refused: string[] = [];
  const refuse = (error: string) =>
    Response.json({ error, detail: "refused", fields: [] }, { status: 401 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const { pathname, search } = new URL(input, "http://x");
      if (pathname.endsWith("/session")) {
        if (init?.method !== "POST") {
          checks++;
          return Response.json(ended ? { state: "signed_out" } : signedIn);
        }
        if (JSON.parse(String(init.body)).password === "wrong password") {
          return refuse("invalid_credentials");
        }
        ended = false;
        return Response.json(signedIn);
      }
      if (ended && pathname.includes("/v1/")) {
        refused.push(pathname + search);
        return refuse("not_authenticated");
      }
      const answer = answers.find(([suffix]) => pathname.endsWith(suffix));
      return answer
        ? Response.json(answer[1])
        : Response.json({ error: "not_found", detail: "x", fields: [] }, { status: 404 });
    }),
  );
  const client = createQueryClient();
  const router = createAppRouter(client, createMemoryHistory({ initialEntries: [path] }));
  const visits: string[] = [];
  router.history.subscribe(({ location }) => visits.push(location.href));
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return {
    client,
    router,
    refused,
    /** Every address the app went to after the first. */
    visits,
    /** How often the app asked who is signed in. */
    checks: () => checks,
    end: () => {
      ended = true;
    },
    /** What a focused window does with stale data, while the session check is still fresh. */
    refresh: () =>
      act(() => client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "session" })),
  };
}

async function signIn(password = "correct horse battery") {
  await userEvent.type(await screen.findByLabelText("Username"), "ada");
  await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

const signInPage = () => screen.findByRole("heading", { name: "Sign in" });
const settled = () => act(() => new Promise((done) => setTimeout(done, 100)));

describe("a session that ends while a page shows cached content", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it.each([
    [
      "an article",
      "/libraries/acme/payments?version=v1.4.0&path=docs%2Fretries.md#retries",
      () => screen.findByText("Wait before you try again."),
    ],
    [
      "a search",
      "/libraries/acme/payments?version=v1.4.0&q=retry_policy",
      () => screen.findByText("retry_policy", { selector: "mark" }),
    ],
    ["a table", "/jobs?state=running", () => screen.findByRole("link", { name: /payments/ })],
  ])("goes from %s to sign-in once, and comes back", async (_, address, content) => {
    const app = mount(address);
    await content();
    await settled();
    const { href } = app.router.state.location;
    const checks = app.checks();
    app.visits.length = 0;
    app.end();
    await app.refresh();

    expect(await signInPage()).toBeVisible();
    await settled();
    expect(app.router.state.location.search).toEqual({ next: href });
    expect(app.visits).toHaveLength(1);
    expect(app.checks()).toBe(checks);
    // Nothing the account had read stays in memory, and nothing asks for it again.
    expect(
      app.client
        .getQueryCache()
        .getAll()
        .map((q) => q.queryKey[0]),
    ).toEqual(["session"]);
    expect(new Set(app.refused).size).toBe(app.refused.length);

    await signIn();
    expect(await content()).toBeVisible();
    expect(app.router.state.location.href).toBe(href);
  });

  it("leaves a table that polls, with nobody at the window, and stops polling", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const app = mount("/jobs");
    await screen.findByRole("link", { name: /payments/ });
    app.end();
    await act(() => vi.advanceTimersByTimeAsync(2_500));
    expect(await signInPage()).toBeVisible();
    const polls = app.refused.length;
    await act(() => vi.advanceTimersByTimeAsync(25_000));
    expect(app.refused).toHaveLength(polls);
    expect(app.router.state.location.search).toEqual({ next: "/jobs" });
  });
});

describe("a 401 that is the answer to a form", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("keeps the sign-in page and its return address after a wrong password", async () => {
    const app = mount("/account");
    await screen.findByRole("heading", { name: "Account" });
    app.end();
    await app.refresh();
    await signIn("wrong password");
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(screen.getByLabelText("Username")).toHaveValue("ada");
    expect(app.router.state.location.search).toEqual({ next: "/account" });
  });

  it("keeps the page and gives the reason when a new password is refused", async () => {
    const app = mount("/account?tab=sign-in");
    await userEvent.type(await screen.findByLabelText("Current password"), "correct horse battery");
    await userEvent.type(screen.getByLabelText("New password"), "another horse battery");
    await userEvent.type(screen.getByLabelText("Repeat the new password"), "another horse battery");
    app.end();
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/^Your session has ended/)).toBeVisible();
    await settled();
    expect(app.refused).toEqual(["/api/v1/account/password"]);
    expect(app.router.state.location.pathname).toBe("/account");
    expect(screen.getByLabelText("Current password")).toBeVisible();
  });

  it("leaves the token form for the list it refreshes, which is refused too", async () => {
    const app = mount("/account");
    await userEvent.click(await screen.findByRole("button", { name: "New token" }));
    await userEvent.type(screen.getByLabelText("Name"), "laptop");
    app.end();
    await userEvent.click(screen.getByRole("button", { name: "Create token" }));
    expect(await signInPage()).toBeVisible();
    expect(app.refused).toEqual(["/api/v1/tokens", "/api/v1/tokens?limit=50"]);
    expect(app.router.state.location.search).toEqual({ next: "/account" });
  });
});
