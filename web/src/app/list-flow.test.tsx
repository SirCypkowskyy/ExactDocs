import { QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "./query-client";
import { createAppRouter } from "./router";

const json = (body: unknown, status = 200) => Response.json(body, { status });
const refused = (status: number) => json({ error: "x", detail: "d", fields: [] }, status);
const signedIn = {
  state: "signed_in",
  account: { id: "1", username: "ada", role: "admin" },
};
const library = (name: string) => ({
  id: `/acme/${name}`,
  title: name,
  description: "",
  default_version: "v1",
  default_pinned: false,
  source_url: `https://github.com/acme/${name}.git`,
  version_count: 1,
  article_count: 7,
  refs: [],
  tags: [],
  last_imported_at: "2026-11-01T10:00:00Z",
});
const job = (id: string, state: string) => ({
  id,
  kind: "import",
  library: `/acme/${id}`,
  version: "v1",
  state,
  done: 1,
  total: 1,
  problems: [],
  error: null,
  error_code: null,
  origin: "manual",
  created_at: "2026-11-01T10:00:00Z",
  started_at: "2026-11-01T10:00:00Z",
  finished_at: "2026-11-01T10:01:00Z",
  cancelled_by: null,
  cancelled_at: null,
  cancellable: false,
});

/** The app at `path`, where only a filtered list is answered by `filtered`. */
function mount(path: string, filtered: () => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      const url = new URL(String(input), "http://x");
      if (url.pathname.endsWith("/session")) return json(signedIn);
      if (url.pathname.endsWith("/jobs/latest")) return json({ jobs: [] });
      if (url.searchParams.has("q") || url.searchParams.has("state")) return filtered();
      if (url.pathname.endsWith("/libraries")) {
        return json({ libraries: [library("payments")], next_cursor: null, total: 1 });
      }
      if (url.pathname.endsWith("/jobs")) {
        return json({ jobs: [job("payments", "succeeded")], next_cursor: null, total: 1 });
      }
      return json({});
    }),
  );
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  const router = createAppRouter(client, createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

/** Longer than the 150 ms after which a waiting route would show its skeleton. */
const pastPending = () => new Promise((r) => setTimeout(r, 400));

describe("filtering a list", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("keeps the libraries, the toolbar and the focus while a slow search runs", async () => {
    let answer: (r: Response) => void = () => {};
    const router = mount("/", () => new Promise<Response>((r) => (answer = r)));
    await screen.findByRole("link", { name: "payments" });
    const box = screen.getByRole("searchbox", { name: "Find a library" });

    await userEvent.type(box, "ledger");
    await waitFor(() => expect(router.state.location.search).toEqual({ q: "ledger" }));
    await pastPending();

    expect(screen.getByRole("searchbox", { name: "Find a library" })).toBe(box);
    expect(box).toHaveFocus();
    expect(screen.getByRole("link", { name: "payments" })).toBeInTheDocument();
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");

    answer(json({ libraries: [library("ledger")], next_cursor: null, total: 1 }));
    expect(await screen.findByRole("link", { name: "ledger" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "payments" })).not.toBeInTheDocument();
    expect(box).toHaveFocus();
  });

  it("says in the table that a search failed, and leaves the box to change it", async () => {
    mount("/", () => refused(500));
    await screen.findByRole("link", { name: "payments" });
    const box = screen.getByRole("searchbox", { name: "Find a library" });

    await userEvent.type(box, "ledger");

    expect(await screen.findByText(/Couldn't load libraries\./)).toBeInTheDocument();
    expect(box).toBeInTheDocument();
    expect(box).toHaveValue("ledger");
    expect(
      screen.queryByRole("heading", { name: "This page couldn't be loaded" }),
    ).not.toBeInTheDocument();
  });

  it("leads to sign-in when the session ended before the search", async () => {
    const router = mount("/", () => refused(401));
    await screen.findByRole("link", { name: "payments" });

    await userEvent.type(screen.getByRole("searchbox", { name: "Find a library" }), "ledger");

    await waitFor(() => expect(router.state.location.pathname).toBe("/sign-in"));
  });

  it("keeps the jobs and the toolbar while a slow filter runs", async () => {
    mount("/jobs", () => new Promise<Response>(() => {}));
    await screen.findByText("/acme/payments");
    await userEvent.click(screen.getByRole("button", { name: "State" }));
    await userEvent.click(await screen.findByRole("option", { name: "failed" }));
    await userEvent.keyboard("{Escape}");
    await pastPending();

    expect(screen.getByRole("button", { name: "State, 1 selected" })).toBeInTheDocument();
    expect(screen.getByText("/acme/payments")).toBeInTheDocument();
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
  });
});
