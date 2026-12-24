import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TestRouter } from "@/shared/lib/test-router";
import { LibrarySettingsPage } from "./index";
import type { LibraryRetrieval } from "./model/retrieval";

/*
 * The advanced fields of the AI form: what each one sends, which refusal it shows and when it can
 * be used. The pipeline, the modes and the single settings are in ai.test.tsx.
 */

const library = {
  id: "/acme/payments",
  title: "Payments",
  description: "",
  source_url: "https://github.com/acme/payments",
  host: "github",
  default_branch: "main",
  settings: { include_paths: [], exclude_paths: [], tag_rules: [], chunking: {} },
  default_version: "v1",
  versions: [],
};

const NO_BUDGETS = { daily_usd: null, monthly_usd: null, daily_tokens: null, monthly_tokens: null };

const STORED: LibraryRetrieval = {
  library: "/acme/payments",
  mode: null,
  instance_mode: null,
  effective_mode: "hybrid",
  fallback_reason: null,
  available_modes: ["bm25", "hybrid"],
  modes: (["bm25", "vector", "hybrid", "hybrid_hyde", "agentic"] as const).map((mode) => ({
    mode,
    available: true,
    allowed: true,
    missing_roles: [],
    vector_store: true,
  })),
  configured_roles: ["embedding"],
  ai_enabled: true,
  llm: null,
  judge: null,
  reranker: null,
  llm_thinking: null,
  judge_thinking: null,
  rerank_top_n: null,
  effective_rerank_top_n: 32,
  rerank_with: null,
  instance_rerank_with: "cross_encoder",
  effective_reranker: null,
  budgets: NO_BUDGETS,
  budget_ceilings: { daily_usd: 2, monthly_usd: 30, daily_tokens: 4000, monthly_tokens: 50_000 },
  repo_guidance: "off",
};

/** Answers the page; every body sent to the retrieval settings is kept. */
function serve(stored = STORED) {
  const saved: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/v1/ai/providers")) {
        return Response.json({
          providers: ["corp", "lab"].map((name) => ({ name, unsupported: null })),
        });
      }
      if (url.endsWith("/v1/ai/roles")) return Response.json({ roles: [] });
      if (url.endsWith("/retrieval")) {
        if (init?.method !== "PUT") return Response.json(stored);
        const body = JSON.parse(String(init.body));
        saved.push(body);
        return Response.json({ ...stored, ...body });
      }
      return new Response("{}", { status: 404 });
    }),
  );
  return saved;
}

async function open() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <TestRouter
        pages={{
          "/libraries/$owner/$repo/settings": () => (
            <LibrarySettingsPage
              owner="acme"
              repo="payments"
              library={library as never}
              jobs={{ Import: () => null, Line: () => null, Preview: () => null } as never}
            />
          ),
        }}
        start="/libraries/acme/payments/settings"
      />
    </QueryClientProvider>,
  );
  await screen.findByLabelText("LLM profile");
}

const field = (label: string) => screen.getByLabelText(label);
const type = (label: string, text: string) => userEvent.type(field(label), text);
const pick = async (label: string, option: string) => {
  await vi.waitFor(() => expect(field(label)).toBeEnabled());
  await userEvent.selectOptions(field(label), option);
};
const save = () => userEvent.click(screen.getByRole("button", { name: "Save AI settings" }));
const details = () => field("Candidates to rerank").closest("details") as HTMLDetailsElement;

const BUDGETS = [
  "US dollars per day",
  "US dollars per month",
  "Tokens per day",
  "Tokens per month",
] as const;

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the advanced AI fields", () => {
  it("sends each field under its own name", async () => {
    const saved = serve();
    await open();
    await pick("LLM profile", "corp");
    await type("LLM model", "writer");
    await pick("Judge profile", "lab");
    await type("Judge model", "grader");
    await pick("Reranker profile", "corp");
    await type("Reranker model", "sorter");
    await pick("LLM thinking", "low");
    await pick("Judge thinking", "high");
    await type("Candidates to rerank", "25");
    await pick("Rerank with", "judge");
    await pick("Repository guidance (AGENTS.md / CLAUDE.md)", "notes");
    for (const [i, label] of BUDGETS.entries()) await type(label, String(i + 1));
    await save();
    await vi.waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toEqual({
      mode: null,
      ai_enabled: true,
      llm: "corp:writer",
      judge: "lab:grader",
      reranker: "corp:sorter",
      llm_thinking: "low",
      judge_thinking: "high",
      rerank_top_n: 25,
      rerank_with: "judge",
      repo_guidance: "notes",
      budgets: { daily_usd: 1, monthly_usd: 2, daily_tokens: 3, monthly_tokens: 4 },
    });
  });

  it("shows each refusal at its own field and clears only the one that is edited", async () => {
    const saved = serve();
    await open();
    await pick("LLM profile", "corp");
    await pick("Judge profile", "corp");
    await pick("Reranker profile", "corp");
    await type("Candidates to rerank", "900");
    await type("US dollars per day", "3");
    await type("US dollars per month", "x");
    await type("Tokens per day", "1.5");
    await type("Tokens per month", "60000");
    await save();
    const refusal = {
      "LLM model": /Name the model/,
      "Judge model": /Name the model/,
      "Reranker model": /Name the model/,
      "Candidates to rerank": /1 to 200/,
      "US dollars per day": /at most 2 USD/,
      "US dollars per month": /above 0/,
      "Tokens per day": /whole number/i,
      "Tokens per month": /at most 50,000/,
    };
    for (const [label, words] of Object.entries(refusal)) {
      expect(field(label)).toBeInvalid();
      expect(field(label)).toHaveAccessibleDescription(words);
    }
    expect(field("LLM model")).toHaveFocus();
    expect(saved).toHaveLength(0);

    await type("Tokens per day", "0");
    expect(field("Tokens per day")).toBeValid();
    for (const label of Object.keys(refusal).filter((l) => l !== "Tokens per day")) {
      expect(field(label)).toBeInvalid();
    }
  });

  it("says the most each limit may be, and the instance's number of candidates", async () => {
    serve();
    await open();
    const most = [/2 USD/, /30 USD/, /4,000 tokens/, /50,000 tokens/];
    for (const [i, label] of BUDGETS.entries()) {
      expect(field(label)).toHaveAccessibleDescription(most[i] as RegExp);
    }
    expect(field("Candidates to rerank")).toHaveAttribute("placeholder", "32");
  });

  it("opens the section for a refusal inside it, and keeps it open once it is right", async () => {
    serve({ ...STORED, budgets: { ...NO_BUDGETS, daily_usd: 1 } });
    await open();
    expect(details().open).toBe(true);
    await userEvent.clear(field("US dollars per day"));
    await type("US dollars per day", "0");
    await userEvent.click(details().querySelector("summary") as HTMLElement);
    await vi.waitFor(() => expect(details().open).toBe(false));
    await save();
    await vi.waitFor(() => expect(details().open).toBe(true));
    expect(field("US dollars per day")).toBeInvalid();
  });

  it("starts closed without settings of its own", async () => {
    serve();
    await open();
    expect(details().open).toBe(false);
  });

  it("turns the models and the guidance off with AI, and leaves the spend limits", async () => {
    serve();
    await open();
    await pick("LLM profile", "corp");
    await userEvent.click(field("Use AI providers for this library"));
    for (const label of [
      "LLM profile",
      "LLM model",
      "LLM thinking",
      "Candidates to rerank",
      "Rerank with",
      "Repository guidance (AGENTS.md / CLAUDE.md)",
    ]) {
      expect(field(label)).toBeDisabled();
    }
    for (const label of BUDGETS) expect(field(label)).toBeEnabled();
  });
});
