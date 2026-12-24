import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { TooltipProvider } from "@/shared/ui/tooltip";
import {
  aiUsageQueryOptions,
  healthQueryOptions,
  releaseCheckQueryOptions,
} from "./api/instance-status";
import { POLL_MS } from "./constants";
import { InstanceBanner, ReleaseCheckSetting } from "./index";
import { type AiUsage, noticesOf } from "./model/notices";

const NOW = Date.parse("2026-11-24T12:00:00Z");

interface State {
  reindex?: boolean;
  vector?: string | null;
  /** Reached instance budgets: `day` resets at midnight, `month` on the 1st. */
  reached?: ("day" | "month")[];
  /** The day window's start, to move to the next day. */
  day?: string;
  /** A newer release the release check found. */
  latest?: string;
  /** `update_check` is set in the server's configuration. */
  configured?: boolean;
}

function releaseOf({ latest, configured = false }: State) {
  return {
    enabled: latest !== undefined || configured,
    configured,
    running: "0.11.0",
    latest: latest ?? null,
    update_available: latest !== undefined,
    release_notes:
      latest === undefined
        ? null
        : `https://github.com/SirCypkowskyy/ExactDocs/releases/tag/v${latest}`,
    checked_at: null,
  };
}

const budget = (window: "day" | "month", reached: boolean, day = "2026-11-24") => ({
  window,
  window_start: window === "day" ? day : "2026-11-01",
  resets_at: window === "day" ? "2026-11-25T00:00:00Z" : "2026-12-01T00:00:00Z",
  usd_limit: 10,
  usd_left: reached ? 0 : 5,
  tokens_limit: null,
  tokens_left: null,
  reached,
  own_usd_limit: null,
  own_tokens_limit: null,
});

const spent = {
  input_tokens: 0,
  output_tokens: 0,
  tokens: 0,
  local_tokens: 0,
  requests: 0,
  usd: 0,
  unpriced_requests: 0,
};

function usageOf({ reached = [], day }: State): AiUsage {
  return {
    at: "2026-11-24T12:00:00Z",
    llm_searches_per_minute: null,
    scopes: [
      {
        scope: "instance",
        id: "",
        day: spent,
        month: spent,
        budgets: [
          budget("day", reached.includes("day"), day),
          budget("month", reached.includes("month")),
        ],
      },
      {
        // Another scope's reached budget is not the instance's.
        scope: "library",
        id: "/acme/payments",
        day: spent,
        month: spent,
        budgets: [budget("day", true)],
      },
    ],
  } as AiUsage;
}

function serve(state: State) {
  const fetchMock = vi.fn(async (input: string) => {
    const path = new URL(String(input), "http://x").pathname;
    if (path === "/api/health") {
      return Response.json({
        status: "ok",
        version: "1.0.0",
        database_reachable: true,
        schema_revision: "abc",
        search_index_format: 2,
        reindex_required: state.reindex ?? false,
        search_engine: "fts5",
        vector_store_missing: state.vector ?? null,
      });
    }
    if (path === "/api/v1/ai/usage") return Response.json(usageOf(state));
    if (path === "/api/v1/instance/release-check") return Response.json(releaseOf(state));
    return Response.json({ error: "not_found" }, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function OperatorShell() {
  return (
    <>
      <InstanceBanner operator />
      <Page />
    </>
  );
}

function ReaderShell() {
  return (
    <>
      <InstanceBanner operator={false} />
      <Page />
    </>
  );
}

function Page() {
  return (
    <main id="main">
      <h1 tabIndex={-1}>Libraries</h1>
    </main>
  );
}

function renderBanner(operator = true) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <TestRouter
          pages={{ "/": operator ? OperatorShell : ReaderShell, "/ai": () => <p>AI page</p> }}
        />
      </TooltipProvider>
    </QueryClientProvider>,
  );
}

const region = () => screen.findByRole("status", { name: "Instance notices" });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  sessionStorage.clear();
  localStorage.clear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  resetPreferences();
});

describe("which notices the instance raises", () => {
  it("raises nothing for a healthy instance", () => {
    expect(noticesOf({ status: "ok", reindex_required: false }, usageOf({}))).toEqual([]);
    expect(noticesOf(undefined, undefined)).toEqual([]);
  });

  it("raises nothing from a payload of another shape", () => {
    expect(noticesOf({ status: "ok" }, {} as AiUsage)).toEqual([]);
    expect(
      noticesOf({ status: "ok", vector_store_missing: 1 as never }, {
        scopes: [{ scope: "instance" }],
      } as unknown as AiUsage),
    ).toEqual([]);
  });

  it("puts the reindex first, then the vector store, then the budget", () => {
    const notices = noticesOf(
      { status: "ok", reindex_required: true, vector_store_missing: "vector" },
      usageOf({ reached: ["day"] }),
    );
    expect(notices.map((n) => n.kind)).toEqual(["reindex", "vector-store", "budget"]);
    expect(notices[0]?.dismissible).toBe(false);
  });

  it("names the month's budget when both the day's and the month's are reached", () => {
    const [notice] = noticesOf(undefined, usageOf({ reached: ["day", "month"] }));
    expect(notice).toMatchObject({
      kind: "budget",
      window: "month",
      condition: "month:2026-11-01",
    });
  });

  it("polls once a minute, and not while the tab is hidden", () => {
    for (const options of [
      healthQueryOptions(),
      aiUsageQueryOptions(),
      releaseCheckQueryOptions(),
    ]) {
      expect(options.refetchInterval).toBe(POLL_MS);
      expect(POLL_MS).toBe(60_000);
      expect(options.refetchIntervalInBackground).toBe(false);
    }
  });
});

describe("the instance banner", () => {
  it("shows operators nothing, and asks nothing, when they are not operators", async () => {
    const fetchMock = serve({ reindex: true, vector: "sqlite-vec", reached: ["day"] });
    renderBanner(false);
    expect(await screen.findByRole("heading", { name: "Libraries" })).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("stays empty on a healthy instance", async () => {
    const fetchMock = serve({});
    const { container } = renderBanner();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    await screen.findByRole("heading", { name: "Libraries" });
    // The live region waits, empty and unnamed: no extra status on every page.
    expect(container.querySelector('[aria-live="polite"]')).toBeEmptyDOMElement();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("says the search index needs a rebuild, copies the command, and cannot be dismissed", async () => {
    serve({ reindex: true });
    const user = userEvent.setup();
    renderBanner();
    const status = await region();
    expect(
      await within(status).findByText(/The search index needs a rebuild after the upgrade/),
    ).toBeInTheDocument();
    expect(within(status).getByText("exactdocs reindex")).toBeInTheDocument();
    expect(within(status).queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();

    await user.click(within(status).getByRole("button", { name: "Copy the command" }));
    expect(await navigator.clipboard.readText()).toBe("exactdocs reindex");
    expect(within(status).getByRole("button", { name: "Copied" })).toBeInTheDocument();
  });

  it("names the vector store's missing extension, and remembers a dismissal for the session", async () => {
    serve({ vector: "sqlite-vec" });
    const user = userEvent.setup();
    const { unmount } = renderBanner();
    const status = await region();
    expect(await within(status).findByText("sqlite-vec")).toBeInTheDocument();
    expect(within(status).getByText(/Hybrid search is off/)).toBeInTheDocument();
    expect(within(status).getByRole("link", { name: "Embedding status" })).toHaveAttribute(
      "href",
      "/ai#embedding",
    );

    await user.click(within(status).getByRole("button", { name: "Dismiss" }));
    expect(within(status).queryByText(/Hybrid search is off/)).not.toBeInTheDocument();
    // Nothing left: focus goes to the page's heading, not to <body>.
    expect(screen.getByRole("heading", { name: "Libraries" })).toHaveFocus();
    expect(JSON.parse(sessionStorage.getItem("exactdocs-dismissed-notices") ?? "[]")).toEqual([
      "vector-store:sqlite-vec",
    ]);

    // A reload in the same session keeps it away.
    unmount();
    serve({ reindex: true, vector: "sqlite-vec" });
    renderBanner();
    // The same answer that raises the reindex notice no longer raises the dismissed one.
    expect(await screen.findByText(/The search index needs a rebuild/)).toBeInTheDocument();
    expect(screen.queryByText(/Hybrid search is off/)).not.toBeInTheDocument();
  });

  it("shows a dismissed notice again when its condition changes", async () => {
    sessionStorage.setItem(
      "exactdocs-dismissed-notices",
      JSON.stringify(["vector-store:sqlite-vec", "budget:day:2026-11-23"]),
    );
    serve({ vector: "vector", reached: ["day"], day: "2026-11-24" });
    renderBanner();
    const status = await region();
    expect(await within(status).findByText("vector")).toBeInTheDocument();
    expect(
      await within(status).findByText(/The instance's AI budget for today is reached/),
    ).toBeInTheDocument();
  });

  it("says the instance's AI budget is reached, when it resets, and links to usage and budgets", async () => {
    serve({ reached: ["day"] });
    const user = userEvent.setup();
    renderBanner();
    const status = await region();
    expect(
      await within(status).findByText(
        "The instance's AI budget for today is reached. Searches skip their paid AI steps until it resets in 12 hours.",
        { exact: false },
      ),
    ).toBeInTheDocument();
    const link = within(status).getByRole("link", { name: "Usage and budgets" });
    expect(link).toHaveAttribute("href", "/ai#usage");
    await user.click(link);
    expect(await screen.findByText("AI page")).toBeInTheDocument();
  });

  it("moves focus to the next notice when one is dismissed", async () => {
    serve({ vector: "sqlite-vec", reached: ["month"] });
    const user = userEvent.setup();
    renderBanner();
    const status = await region();
    await within(status).findByText(/this month is reached/);
    const [first, second] = within(status).getAllByRole("button", { name: "Dismiss" });
    // Each Dismiss is told apart by the notice it closes.
    expect(first).toHaveAccessibleDescription(/Hybrid search is off/);
    expect(second).toHaveAccessibleDescription(/this month is reached/);
    await user.click(first as HTMLElement);
    expect(within(status).getByRole("button", { name: "Dismiss" })).toHaveFocus();
  });

  it("moves focus to the reindex notice's action, which has no Dismiss", async () => {
    serve({ reindex: true, vector: "sqlite-vec" });
    const user = userEvent.setup();
    renderBanner();
    const status = await region();
    await user.click(await within(status).findByRole("button", { name: "Dismiss" }));
    expect(within(status).getByRole("button", { name: "Copy the command" })).toHaveFocus();
  });

  it("still dismisses when the browser refuses storage", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("denied", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("denied", "SecurityError");
    });
    serve({ vector: "sqlite-vec" });
    const user = userEvent.setup();
    renderBanner();
    const status = await region();
    await within(status).findByText(/Hybrid search is off/);
    await user.click(within(status).getByRole("button", { name: "Dismiss" }));
    expect(within(status).queryByText(/Hybrid search is off/)).not.toBeInTheDocument();
  });

  it("names a newer release, links to its notes and the upgrade guide, and keeps it dismissed", async () => {
    serve({ latest: "0.12.0" });
    const user = userEvent.setup();
    const { unmount } = renderBanner();
    const status = await region();
    expect(
      await within(status).findByText("ExactDocs 0.12.0 is out; this server runs 0.11.0."),
    ).toBeInTheDocument();
    expect(within(status).getByRole("link", { name: /Release notes/ })).toHaveAttribute(
      "href",
      "https://github.com/SirCypkowskyy/ExactDocs/releases/tag/v0.12.0",
    );
    expect(within(status).getByRole("link", { name: /How to upgrade/ })).toHaveAttribute(
      "href",
      "https://sircypkowskyy.github.io/ExactDocs/deployment/upgrading/",
    );

    await user.click(within(status).getByRole("button", { name: "Dismiss" }));
    expect(within(status).queryByText(/0\.12\.0 is out/)).not.toBeInTheDocument();
    unmount();

    // A new browser session still keeps 0.12.0 away; the next release shows again.
    sessionStorage.clear();
    serve({ latest: "0.12.0", reindex: true });
    const { unmount: again } = renderBanner();
    expect(await screen.findByText(/The search index needs a rebuild/)).toBeInTheDocument();
    expect(screen.queryByText(/0\.12\.0 is out/)).not.toBeInTheDocument();
    again();
    serve({ latest: "0.13.0" });
    renderBanner();
    expect(await screen.findByText(/ExactDocs 0\.13\.0 is out/)).toBeInTheDocument();
  });

  it("speaks Polish", async () => {
    setPreferences({ language: "pl" });
    serve({ reindex: true, vector: "vector", reached: ["day"], latest: "0.12.0" });
    renderBanner();
    const status = await screen.findByRole("status", { name: "Komunikaty instancji" });
    expect(
      await within(status).findByText("Wydano ExactDocs 0.12.0; ten serwer działa na 0.11.0."),
    ).toBeInTheDocument();
    expect(within(status).getByRole("link", { name: /Jak zaktualizować/ })).toBeInTheDocument();
    expect(
      await within(status).findByText(/Po aktualizacji indeks wyszukiwania trzeba przebudować/),
    ).toBeInTheDocument();
    expect(within(status).getByRole("button", { name: "Kopiuj polecenie" })).toBeInTheDocument();
    expect(within(status).getByRole("link", { name: "Stan embeddingu" })).toBeInTheDocument();
    expect(within(status).getByText(/Wyszukiwanie hybrydowe jest wyłączone/)).toBeInTheDocument();
    expect(
      await within(status).findByText(
        "Dzienny budżet AI instancji został wyczerpany. Wyszukiwania pomijają płatne kroki AI, dopóki się nie odnowi (za 12 godzin).",
        { exact: false },
      ),
    ).toBeInTheDocument();
    expect(within(status).getByRole("link", { name: /Użycie i budżety/ })).toBeInTheDocument();
    expect(within(status).getAllByRole("button", { name: "Zamknij komunikat" })).toHaveLength(3);
  });
});

describe("the release check's switch", () => {
  function renderSetting() {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={queryClient}>
        <ReleaseCheckSetting />
      </QueryClientProvider>,
    );
  }

  it("is off by default and switches the check on", async () => {
    const fetchMock = serve({});
    fetchMock.mockImplementation(async (_input: string, init?: RequestInit) => {
      if (init?.method === "PUT") {
        expect(JSON.parse(String(init.body))).toEqual({ enabled: true });
        return Response.json(releaseOf({ latest: "0.12.0" }));
      }
      return Response.json(releaseOf({}));
    });
    const user = userEvent.setup();
    renderSetting();
    const toggle = await screen.findByRole("switch", { name: "Release check" });
    await waitFor(() => expect(toggle).toBeEnabled());
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    await waitFor(() => expect(toggle).toBeChecked());
  });

  it("turns at once, and turns back with the reason when the server refuses", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    serve({}).mockImplementation(async (_input: string, init?: RequestInit) => {
      if (init?.method !== "PUT") return Response.json(releaseOf({}));
      await gate;
      return Response.json({ error: "internal" }, { status: 503 });
    });
    renderSetting();
    const toggle = await screen.findByRole("switch", { name: "Release check" });
    await waitFor(() => expect(toggle).toBeEnabled());
    await userEvent.click(toggle);
    expect(toggle).toBeChecked();
    release();
    expect(await screen.findByRole("alert")).toHaveTextContent(/Couldn't save.*error 503/);
    expect(toggle).not.toBeChecked();
  });

  it("says when the setting could not be loaded, instead of showing it as off", async () => {
    serve({}).mockImplementation(async () => Response.json({ error: "x" }, { status: 500 }));
    renderSetting();
    expect(await screen.findByRole("alert")).toHaveTextContent(/Couldn't load this setting/);
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("cannot change a check the server's configuration sets", async () => {
    serve({ configured: true });
    renderSetting();
    expect(await screen.findByText(/Set by update_check/)).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Release check" })).toBeDisabled();
  });
});
