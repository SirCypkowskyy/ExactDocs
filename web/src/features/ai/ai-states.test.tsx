import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { messagesFor } from "@/shared/lib/i18n";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { TooltipProvider } from "@/shared/ui/tooltip";
import { embeddingProgressQueryOptions } from "./api/ai";
import { AccountModeSettings, ModesSection } from "./components/mode-settings";
import { EMBEDDING_POLL_MS } from "./constants";
import { AiPage } from "./index";
import { messages } from "./messages";

/*
 * What the AI page and the account's search mode show while something is slow, after it failed,
 * and when a refresh fails over data that is already on screen.
 */

const thinking = { thinking_configured: false, thinking_unsupported: null };
const judge = { role: "judge", model: "corp:judge-1", source: "instance", profile_exists: true };
const space = {
  id: 1,
  profile_kind: "local",
  model: "e5",
  dimensions: 3,
  state: "building",
  current: true,
  created_at: "2026-11-01T10:00:00Z",
  activated_at: null,
  versions: 1,
  versions_embedded: 1,
  chunks: 1,
  chunks_embedded: 1,
};
const check = (error: string) => ({
  checks: [
    {
      role: "judge",
      profile: "corp",
      model: "judge-1",
      status: "error",
      latency_ms: 1,
      served_model: null,
      dimensions: null,
      error,
    },
  ],
});
const mode = (name: string) => ({
  mode: name,
  available: true,
  allowed: true,
  missing_roles: [],
  vector_store: true,
});
const group = (subject: string) => ({
  kind: "group",
  subject,
  modes: ["bm25"],
  configured: false,
});

const DATA: Record<string, unknown> = {
  "GET /ai/roles": { roles: [{ ...judge, ...thinking, thinking: "low", own_thinking: "low" }] },
  "GET /ai/providers": {
    providers: [
      { name: "corp", kind: "local", origin: "api", key: "none", base_url: null, roles: [] },
    ],
  },
  "GET /ai/embedding": { model: "corp:e5", spaces: [space] },
  "GET /ai/usage": { at: "2026-11-11T10:00:00Z", llm_searches_per_minute: 30, scopes: [] },
  "GET /ai/mode-rules": {
    rules: [group("docs"), group("ops")],
    instance_mode: null,
    modes: [mode("bm25"), mode("hybrid")],
  },
  "GET /account/retrieval": {
    mode: null,
    instance_mode: null,
    effective_mode: "bm25",
    fallback_reason: null,
    limited: false,
    modes: [mode("bm25"), mode("hybrid")],
  },
};

const failure = (status = 500, detail = "boom") =>
  Response.json({ error: "internal_error", detail, fields: [] }, { status });

type Answer = (body: unknown) => Response | Promise<Response>;

/** Serves `DATA`; `on` answers one request ("PUT /ai/roles/judge") its own way from then on. */
function serve() {
  const own = new Map<string, Answer>();
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace(/^.*\/v1/, "").replace(/\?.*$/, "");
      const key = `${init?.method ?? "GET"} ${path}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      const answer = own.get(key);
      if (answer) return answer(body);
      return key in DATA ? Response.json(DATA[key]) : new Response("{}", { status: 404 });
    }),
  );
  return { calls, on: (key: string, answer: Answer) => void own.set(key, answer) };
}

/** An answer that waits until the test gives it. */
function held() {
  const waiting: ((response: Response) => void)[] = [];
  return {
    answer: () => new Promise<Response>((resolve) => void waiting.push(resolve)),
    give: async (response: Response) => {
      await waitFor(() => expect(waiting.length).toBeGreaterThan(0));
      await act(async () => waiting.shift()?.(response));
    },
  };
}

function show(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <TooltipProvider>{ui}</TooltipProvider>
    </QueryClientProvider>,
  );
  return client;
}

const showPage = () =>
  show(
    <TestRouter
      history={createMemoryHistory({ initialEntries: ["/ai"] })}
      pages={{ "/ai": AiPage }}
    />,
  );

async function refresh(client: QueryClient) {
  await act(async () => {
    await client.refetchQueries();
    // The page hears of the failure a tick later.
    await new Promise((done) => setTimeout(done));
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  resetPreferences();
});

describe("the AI page when a request fails", () => {
  it("keeps what it shows when a refresh fails", async () => {
    const server = serve();
    const client = showPage();
    await screen.findByRole("heading", { name: "corp" });
    await screen.findByText("Space 1: e5");
    await screen.findByText("docs");
    for (const key of Object.keys(DATA)) server.on(key, () => failure());
    await refresh(client);
    // The providers and roles, the embedding progress and the usage table each say so.
    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(3);
    for (const alert of alerts)
      expect(alert).toHaveTextContent(/may be out of date.*server failed to answer/);
    expect(screen.getByRole("heading", { name: "corp" })).toBeInTheDocument();
    expect(screen.getByLabelText("Judge thinking")).toHaveValue("low");
    expect(screen.getByText("Space 1: e5")).toBeInTheDocument();
    expect(screen.getByText("docs")).toBeInTheDocument();
    expect(screen.getByText(/per caller: 30/)).toBeInTheDocument();
  });

  it("says which block failed and why, and loads it on another try", async () => {
    const server = serve();
    server.on("GET /ai/roles", () => failure());
    showPage();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Couldn't load the roles. The server failed to answer (error 500).",
    );
    server.on("GET /ai/roles", () => Response.json(DATA["GET /ai/roles"]));
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByLabelText("Judge thinking")).toHaveValue("low");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("asks for the embedding progress again only while something is being embedded", () => {
    const interval = embeddingProgressQueryOptions().refetchInterval as (query: unknown) => unknown;
    const every = (...spaces: object[]) => interval({ state: { data: { model: "e5", spaces } } });
    const active = { ...space, state: "active" };
    expect(interval({ state: {} })).toBe(false);
    expect(every(space)).toBe(EMBEDDING_POLL_MS);
    expect(every({ ...active, chunks: 2 })).toBe(EMBEDDING_POLL_MS);
    expect(every(active, { ...active, current: false, chunks: 2 })).toBe(false);
  });

  it("counts one version and one check in the singular", () => {
    const en = messagesFor(messages, "en");
    expect(en.embedding.progress(0, 0, 1, 0, 1)).toBe("0%: 0 of 1 chunk, 0 of 1 version");
    expect(en.providers.someFailed("corp", 1, 1)).toBe("corp: 1 of 1 check failed");
    expect(en.providers.someFailed("corp", 1, 2)).toBe("corp: 1 of 2 checks failed");
  });
});

describe("the thinking level", () => {
  it("shows the choice at once, and the saved one again with the reason when it is refused", async () => {
    const server = serve();
    const save = held();
    server.on("PUT /ai/roles/judge", save.answer);
    showPage();
    const level = await screen.findByLabelText("Judge thinking");
    await userEvent.selectOptions(level, "high");
    expect(level).toHaveValue("high");
    await save.give(failure());
    await waitFor(() => expect(level).toHaveValue("low"));
    expect(level).toHaveAccessibleDescription(
      /Couldn't set the thinking level\. The server failed to answer/,
    );
  });

  it("sends a second choice after the first, so the last one stands", async () => {
    const server = serve();
    const save = held();
    server.on("PUT /ai/roles/judge", save.answer);
    showPage();
    const level = await screen.findByLabelText("Judge thinking");
    await userEvent.selectOptions(level, "high");
    await userEvent.selectOptions(level, "medium");
    expect(level).toHaveValue("medium");
    const puts = () => server.calls.filter((c) => c.key.startsWith("PUT")).map((c) => c.body);
    expect(puts()).toEqual([{ thinking: "high" }]);
    for (const own_thinking of ["high", "medium"]) {
      const saved = { ...judge, ...thinking, thinking: own_thinking, own_thinking };
      server.on("GET /ai/roles", () => Response.json({ roles: [saved] }));
      await save.give(Response.json(saved));
      expect(level).toHaveValue("medium");
    }
    expect(puts()).toEqual([{ thinking: "high" }, { thinking: "medium" }]);
  });
});

describe("a provider's check", () => {
  it("keeps the last results while a new check runs, and drops them when it fails", async () => {
    const server = serve();
    const run = held();
    server.on("POST /ai/providers/corp/check", run.answer);
    showPage();
    const button = await screen.findByRole("button", { name: "Check corp" });
    const status = () => within(screen.getByLabelText("corp check"));
    await userEvent.click(button);
    expect(status().getByText("Checking corp…")).toBeInTheDocument();
    await run.give(Response.json(check("401 Unauthorized")));
    expect(await status().findByText(/401 Unauthorized/)).toBeInTheDocument();
    expect(status().queryByText("Checking corp…")).not.toBeInTheDocument();

    await userEvent.click(button);
    expect(status().getByText("Checking corp…")).toBeInTheDocument();
    expect(status().getByText(/401 Unauthorized/)).toBeInTheDocument();
    await run.give(failure());
    expect(await status().findByText(/Couldn't check corp\. The server failed/)).toBeVisible();
    expect(status().queryByText(/401 Unauthorized/)).not.toBeInTheDocument();
  });
});

describe("the account's search mode", () => {
  it("shows the choice at once, and the saved one again with the reason when it is refused", async () => {
    setPreferences({ language: "pl" });
    const server = serve();
    const save = held();
    server.on("PUT /account/retrieval", save.answer);
    show(<AccountModeSettings />);
    const none = await screen.findByRole("radio", { name: "Bez własnego trybu domyślnego" });
    const bm25 = screen.getByRole("radio", { name: "BM25" });
    await userEvent.click(bm25);
    expect(bm25).toBeChecked();
    await save.give(failure());
    await waitFor(() => expect(none).toBeChecked());
    expect(bm25).not.toBeChecked();
    expect(screen.getByRole("group", { name: "Twój tryb domyślny" })).toHaveAccessibleDescription(
      /Nie udało się zapisać Twojego trybu wyszukiwania\. Serwer nie obsłużył żądania/,
    );
  });

  it("keeps the picker when a refresh fails", async () => {
    const server = serve();
    const client = show(<AccountModeSettings />);
    await screen.findByRole("group", { name: "Your default mode" });
    server.on("GET /account/retrieval", () => failure());
    await refresh(client);
    expect(screen.getByRole("group", { name: "Your default mode" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("the mode rules", () => {
  it("drops the missing-name error as soon as a name is typed", async () => {
    serve();
    show(<ModesSection />);
    await userEvent.click(await screen.findByRole("button", { name: "Add a rule" }));
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));
    const name = screen.getByLabelText("Group name");
    expect(name).toBeInvalid();
    await userEvent.type(name, "d");
    expect(name).not.toBeInvalid();
  });

  it("does not show one rule's failed removal in the dialog of another", async () => {
    const server = serve();
    server.on("DELETE /ai/mode-rules", () => failure());
    show(<ModesSection />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove the rule of docs" }));
    const dialog = within(await screen.findByRole("alertdialog"));
    await userEvent.click(dialog.getByRole("button", { name: "Remove" }));
    expect(await dialog.findByText(/Couldn't remove the rule\. The server failed/)).toBeVisible();
    await userEvent.click(dialog.getByRole("button", { name: "Cancel" }));
    await userEvent.click(await screen.findByRole("button", { name: "Remove the rule of ops" }));
    await screen.findByText("Remove the rule of ops?");
    expect(screen.queryByText(/Couldn't remove the rule/)).not.toBeInTheDocument();
  });
});
