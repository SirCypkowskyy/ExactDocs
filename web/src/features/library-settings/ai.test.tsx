import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aiLabels } from "@/shared/lib/ai-queries";
import { HttpError } from "@/shared/lib/http";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { TestRouter } from "@/shared/lib/test-router";
import { LibrarySettingsPage } from "./index";
import {
  bodyOf,
  ceilingHint,
  type LibraryRetrieval,
  modeSource,
  pipelineSteps,
  profileOptions,
  retrievalDraftOf,
  rolesInUse,
  validateRetrieval,
} from "./model/retrieval";
import { explainRetrievalSave } from "./model/settings";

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

type Status = LibraryRetrieval["modes"][number];

/** Every mode as the server describes it: `missing` names the roles each one lacks. */
const statuses = (missing: Partial<Record<Status["mode"], Status["missing_roles"]>>): Status[] =>
  (["bm25", "vector", "hybrid", "hybrid_hyde", "agentic"] as const).map((mode) => ({
    mode,
    available: !missing[mode],
    allowed: true,
    missing_roles: missing[mode] ?? [],
    vector_store: true,
  }));

const NO_BUDGETS = { daily_usd: null, monthly_usd: null, daily_tokens: null, monthly_tokens: null };

/** An instance with an embedding model only: hybrid is the best mode. */
const HYBRID: LibraryRetrieval = {
  library: "/acme/payments",
  mode: null,
  instance_mode: null,
  effective_mode: "hybrid",
  fallback_reason: null,
  available_modes: ["bm25", "hybrid"],
  modes: statuses({ hybrid_hyde: ["llm"], agentic: ["llm"] }),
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
  budget_ceilings: { ...NO_BUDGETS, daily_usd: 2 },
  repo_guidance: "off",
};

/** What the server answers once AI is off: BM25 only, no role. */
const OFF: LibraryRetrieval = {
  ...HYBRID,
  ai_enabled: false,
  effective_mode: "bm25",
  available_modes: ["bm25"],
  modes: statuses({
    vector: ["embedding"],
    hybrid: ["embedding"],
    hybrid_hyde: ["embedding", "llm"],
    agentic: ["llm"],
  }),
  configured_roles: [],
};

const provider = (name: string, unsupported: string | null = null) => ({
  name,
  kind: "openai-compatible",
  origin: "configuration",
  read_only: true,
  base_url: "https://llm.example.com/v1",
  key: "environment",
  header_names: [],
  proxy: null,
  request_timeout: 30,
  max_retries: 2,
  api_version: null,
  project: null,
  location: null,
  credentials_file: null,
  credentials: null,
  platform: null,
  auth: null,
  resource: null,
  roles: name === "corp" ? ["embedding"] : [],
  unsupported,
});
const PROVIDERS = [provider("corp"), provider("vertex", "needs the [ai] extra")];
const ROLES = [
  {
    role: "embedding",
    model: "corp:text-embedding-3-small",
    source: "instance",
    profile_exists: true,
  },
  { role: "reranker", model: null, source: null, profile_exists: false },
  {
    role: "llm",
    model: "corp:gpt-4.1-mini",
    source: "instance",
    profile_exists: true,
    thinking: "low",
    own_thinking: "low",
    thinking_configured: true,
    thinking_unsupported: null,
  },
  { role: "judge", model: null, source: null, profile_exists: false },
];

type Reply = { status: number; body: unknown };

function serve(
  initial: LibraryRetrieval,
  put?: (body: Record<string, unknown>) => Reply,
  profiles: () => Promise<Response> = async () => Response.json({ providers: PROVIDERS }),
) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  let stored = initial;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      if (url.endsWith("/v1/ai/providers")) return profiles();
      if (url.endsWith("/v1/ai/roles")) return Response.json({ roles: ROLES });
      if (url.endsWith("/retrieval") && method === "PUT") {
        const reply = put?.(body) ?? { status: 200, body: { ...stored, ...body } };
        if (reply.status === 200) stored = reply.body as LibraryRetrieval;
        return Response.json(reply.body, { status: reply.status });
      }
      if (url.endsWith("/retrieval")) return Response.json(stored);
      return new Response("{}", { status: 404 });
    }),
  );
  return calls;
}

const jobs = { Import: () => null, Line: () => null, Preview: () => null };

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <TestRouter
        pages={{
          "/": () => <p>Libraries home</p>,
          "/libraries/$owner/$repo": () => <p>Browse</p>,
          "/libraries/$owner/$repo/settings": () => (
            <LibrarySettingsPage
              owner="acme"
              repo="payments"
              library={library as never}
              jobs={jobs as never}
            />
          ),
        }}
        start="/libraries/acme/payments/settings"
      />
    </QueryClientProvider>,
  );
  return queryClient;
}

const section = async () =>
  within(
    (await screen.findByRole("heading", { name: "Retrieval and AI" })).closest(
      "section",
    ) as HTMLElement,
  );

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("library AI settings", () => {
  it("shows the effective pipeline and disables the modes that cannot run", async () => {
    serve(HYBRID);
    renderPage();
    const ai = await section();

    expect(await ai.findByTestId("effective-mode")).toHaveTextContent("Hybrid");
    expect(ai.getByText("The best mode the instance has configured.")).toBeInTheDocument();
    expect(ai.getByText("Vector search with the embedding model")).toBeInTheDocument();
    expect(ai.getByText("corp:text-embedding-3-small")).toBeInTheDocument();
    const mode = within(ai.getByRole("group", { name: "Retrieval mode" }));
    expect(mode.getAllByRole("radio").map((radio) => radio.getAttribute("aria-disabled"))).toEqual(
      // The best mode available, BM25, Vector and Hybrid can be picked; the LLM modes cannot.
      [null, null, null, null, "true", "true"],
    );
    expect(mode.getByRole("radio", { name: "The best mode available" })).toBeChecked();
    expect(mode.getByRole("radio", { name: "Agentic" })).toHaveAccessibleDescription(
      /Needs an LLM$/,
    );
    expect(mode.getByRole("button", { name: "About Hybrid" })).toBeInTheDocument();
  });

  it("switches a library's AI off and then says nothing is sent", async () => {
    const calls = serve(HYBRID, () => ({ status: 200, body: OFF }));
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    await userEvent.click(ai.getByLabelText("Use AI providers for this library"));
    const mode = within(ai.getByRole("group", { name: "Retrieval mode" }));
    expect(mode.getByRole("radio", { name: "BM25" })).not.toHaveAttribute("aria-disabled");
    expect(mode.getByRole("radio", { name: "Hybrid" })).toHaveAccessibleDescription(
      /AI is off for this library$/,
    );
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    await waitFor(() => expect(ai.getByTestId("effective-mode")).toHaveTextContent("BM25"));
    expect(ai.getByText("No content of this library is sent to any AI provider.")).toBeVisible();
    expect(await ai.findByText("Saved.")).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT");
    expect(put?.body).toMatchObject({ ai_enabled: false, mode: null });
  });

  it("overrides a role with a usable profile only, and asks for its model", async () => {
    const calls = serve(HYBRID);
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    const profile = ai.getByLabelText("LLM profile");
    await waitFor(() =>
      expect(
        within(profile)
          .getAllByRole("option")
          .map((o) => o.textContent),
      ).toEqual(["The instance's", "corp"]),
    );
    await userEvent.selectOptions(profile, "corp");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));
    expect(ai.getByText("Name the model to use.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    await userEvent.type(ai.getByLabelText("LLM model"), "gpt-4.1");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ llm: "corp:gpt-4.1" });
  });

  it("keeps a budget within the instance's and shows the server's refusal", async () => {
    const calls = serve(HYBRID, () => ({
      status: 422,
      body: {
        error: "budget_above_instance",
        detail: "the library's monthly_usd may be at most the instance's 5 USD",
        fields: [],
      },
    }));
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");
    expect(ai.getByText("At most 2 USD, the instance's limit.")).toBeInTheDocument();

    await userEvent.type(ai.getByLabelText("US dollars per day"), "3");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));
    expect(ai.getByText("The instance allows a library at most 2 USD.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    await userEvent.clear(ai.getByLabelText("US dollars per day"));
    await userEvent.type(ai.getByLabelText("US dollars per month"), "50");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    expect(await ai.findByText(/monthly_usd may be at most/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
      budgets: { daily_usd: null, monthly_usd: 50 },
    });
  });
});

describe("thinking levels", () => {
  it("sets the library's own judge thinking level, says what it costs and what applies without", async () => {
    const calls = serve(HYBRID);
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    const llm = ai.getByLabelText("LLM thinking");
    await waitFor(() =>
      expect(within(llm).getAllByRole("option")[0]).toHaveTextContent("The instance's level (Low)"),
    );
    expect(
      within(llm)
        .getAllByRole("option")
        .slice(1)
        .map((o) => o.textContent),
    ).toEqual(["Minimal", "Low", "Medium", "High", "Extra high"]);
    expect(ai.getAllByText(/Thinking tokens are billed as output/)).toHaveLength(2);
    expect(within(ai.getByLabelText("Judge thinking")).getAllByRole("option")[0]).toHaveTextContent(
      "The instance's level",
    );

    await userEvent.selectOptions(ai.getByLabelText("Judge thinking"), "minimal");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
      llm_thinking: null,
      judge_thinking: "minimal",
    });
    expect(await ai.findByText("Saved.")).toBeInTheDocument();
    expect(ai.getByLabelText("Judge thinking")).toHaveValue("minimal");
  });

  it("shows the server's refusal of a level the model cannot take", async () => {
    serve(HYBRID, () => ({
      status: 422,
      body: {
        error: "thinking_unsupported",
        detail: "the llm role's model 'corp:gpt-4.1' cannot take a thinking level",
        fields: [],
      },
    }));
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    await userEvent.selectOptions(ai.getByLabelText("LLM thinking"), "high");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    expect(await ai.findByText(/cannot take a thinking level/)).toBeInTheDocument();
  });
});

describe("choosing what reranks", () => {
  it("lets an admin choose the LLM judge, then shows it in the pipeline", async () => {
    const both = {
      ...HYBRID,
      configured_roles: ["embedding", "reranker", "llm", "judge"] as const,
      effective_reranker: "cross_encoder" as const,
    };
    const calls = serve(both, (body) => ({
      status: 200,
      body: { ...both, ...body, effective_reranker: body.rerank_with ?? "cross_encoder" },
    }));
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");
    expect(ai.getByText("The reranker reorders the best 32")).toBeInTheDocument();

    const choice = ai.getByLabelText("Rerank with");
    expect(choice).toHaveAccessibleDescription(/off by default.*Jina.*LLM judge.*spend limits/);
    expect(ai.getByLabelText("Reranker profile")).toHaveAccessibleDescription(
      /modernbert.*small CPU, leave reranking off/,
    );
    expect(
      within(choice)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["The instance's choice (Cross-encoder)", "Cross-encoder", "LLM judge"]);
    await userEvent.selectOptions(choice, "judge");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    expect(
      await ai.findByText("The LLM judge rates the best 32 in one call and reorders them"),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ rerank_with: "judge" });
  });
});

describe("repository guidance", () => {
  it("lets the owner take the instruction files as untrusted notes, and says what each does", async () => {
    const calls = serve(HYBRID);
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    const guidance = ai.getByLabelText("Repository guidance (AGENTS.md / CLAUDE.md)");
    expect(
      within(guidance)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Off", "Untrusted notes", "Trusted instructions"]);
    expect(ai.getByText(/Imports keep no instruction file/)).toBeInTheDocument();
    await userEvent.selectOptions(guidance, "notes");
    expect(ai.getByText(/never as instructions/)).toBeInTheDocument();
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));

    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ repo_guidance: "notes" });
  });

  it("disables the choice while AI is off", async () => {
    serve(OFF);
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    expect(ai.getByLabelText("Repository guidance (AGENTS.md / CLAUDE.md)")).toBeDisabled();
  });
});

describe("profiles while they load or fail", () => {
  const stored = { ...HYBRID, llm: "corp:gpt-4.1" };

  it("offers the stored override as it is and disables the choice while profiles load", async () => {
    let release: (r: Response) => void = () => {};
    serve(stored, undefined, () => new Promise((resolve) => (release = resolve)));
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    const profile = ai.getByLabelText("LLM profile");
    expect(profile).toBeDisabled();
    expect(ai.getByText("Loading the profiles…")).toBeInTheDocument();
    expect(
      within(profile)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["The instance's", "corp"]);

    release(Response.json({ providers: PROVIDERS }));
    await waitFor(() => expect(ai.getByLabelText("LLM profile")).toBeEnabled());
    expect(ai.queryByText("Loading the profiles…")).not.toBeInTheDocument();
  });

  it("says when the profiles cannot be read, without calling the stored one missing", async () => {
    serve(stored, undefined, async () =>
      Response.json({ error: "internal", detail: "x", fields: [] }, { status: 500 }),
    );
    renderPage();
    const ai = await section();

    expect(await ai.findByText(/The AI profiles could not be read/)).toBeInTheDocument();
    const profile = ai.getByLabelText("LLM profile");
    expect(profile).toBeDisabled();
    expect(within(profile).queryByText(/not available/)).not.toBeInTheDocument();
  });

  it("reads the profiles again on Try again", async () => {
    let healthy = false;
    serve(stored, undefined, async () =>
      healthy
        ? Response.json({ providers: PROVIDERS })
        : Response.json({ error: "internal", detail: "x", fields: [] }, { status: 500 }),
    );
    renderPage();
    const ai = await section();
    healthy = true;
    await userEvent.click(await ai.findByRole("button", { name: "Try again" }));
    await waitFor(() => expect(ai.getByLabelText("LLM profile")).toBeEnabled());
    expect(ai.queryByText(/could not be read/)).not.toBeInTheDocument();
  });

  it("keeps the form and its edits when reading the settings again fails", async () => {
    serve(HYBRID);
    const queryClient = renderPage();
    const ai = await section();
    const budget = await ai.findByLabelText(/US dollars per day/);
    await userEvent.type(budget, "1");
    vi.stubGlobal("fetch", async () => new Response("{}", { status: 500 }));
    await act(() => queryClient.refetchQueries());

    expect(ai.getByLabelText(/US dollars per day/)).toBe(budget);
    expect(budget).toHaveValue("1");
    expect(ai.queryByText(/Couldn't load the retrieval settings/)).not.toBeInTheDocument();
  });

  it("offers to load the settings again when the first load failed", async () => {
    vi.stubGlobal("fetch", async () => new Response("{}", { status: 500 }));
    renderPage();
    const ai = await section();
    expect(await ai.findByText(/Couldn't load the retrieval settings\. .*500/)).toBeInTheDocument();
    serve(HYBRID);
    await userEvent.click(ai.getByRole("button", { name: "Try again" }));
    expect(await ai.findByLabelText(/US dollars per day/)).toBeInTheDocument();
  });

  it("keeps a stored budget above a lowered instance limit, warns, and saves other changes", async () => {
    const lowered = {
      ...HYBRID,
      budgets: { ...NO_BUDGETS, daily_usd: 4 },
      budget_ceilings: { ...NO_BUDGETS, daily_usd: 2 },
    };
    const calls = serve(lowered);
    renderPage();
    const ai = await section();
    await ai.findByTestId("effective-mode");

    expect(
      ai.getByText(/Above the instance's limit of 2 USD, which applies instead/),
    ).toBeVisible();
    await userEvent.type(ai.getByLabelText("Candidates to rerank"), "8");
    await userEvent.click(ai.getByRole("button", { name: "Save AI settings" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
      rerank_top_n: 8,
      budgets: { daily_usd: 4 },
    });
  });
});

describe("retrieval model", () => {
  it("lists only the roles the effective pipeline calls, the library's model first", () => {
    const r = {
      ...HYBRID,
      configured_roles: ["embedding", "reranker", "llm", "judge"] as const,
      effective_reranker: "cross_encoder" as const,
    };
    expect(
      rolesInUse({ ...r, effective_mode: "hybrid_hyde", llm: "own:o3" }, ROLES as never),
    ).toEqual([
      { role: "embedding", model: "corp:text-embedding-3-small", from: "instance" },
      { role: "reranker", model: undefined, from: "instance" },
      { role: "llm", model: "own:o3", from: "library" },
    ]);
    // BM25 calls no model: an instance LLM is configured but not listed.
    expect(
      rolesInUse({ ...r, effective_mode: "bm25", configured_roles: ["llm"] }, ROLES as never),
    ).toEqual([]);
    expect(rolesInUse(r as never, undefined)[0]?.model).toBeUndefined();
  });

  it("lists the reranker step only when one is configured", () => {
    expect(pipelineSteps(HYBRID)).not.toContain("The reranker reorders the best 32");
    expect(
      pipelineSteps({
        ...HYBRID,
        configured_roles: ["embedding", "reranker"],
        effective_reranker: "cross_encoder",
      }).at(-1),
    ).toBe("The reranker reorders the best 32");
  });

  it("shows the LLM judge as the last step and lists its model when it reranks", () => {
    const judged = {
      ...HYBRID,
      configured_roles: ["embedding", "reranker", "llm", "judge"] as const,
      rerank_with: "judge" as const,
      effective_reranker: "judge" as const,
    };
    expect(pipelineSteps(judged).at(-1)).toBe(
      "The LLM judge rates the best 32 in one call and reorders them",
    );
    // The judge defaults to the LLM's model; the cross-encoder is configured but does not run.
    expect(rolesInUse(judged, ROLES as never)).toEqual([
      { role: "embedding", model: "corp:text-embedding-3-small", from: "instance" },
      { role: "judge", model: "corp:gpt-4.1-mini", from: "instance" },
    ]);
  });

  it("shows the agentic pipeline's steps and its single llm role", () => {
    const r = { ...HYBRID, effective_mode: "agentic" as const, configured_roles: ["llm" as const] };
    expect(pipelineSteps(r)).toEqual([
      "An LLM agent browses this version in a sandbox: outlines, articles, chunks and keyword search",
      "Its picks are checked against this version, each with why it was picked",
    ]);
    expect(rolesInUse(r, ROLES as never).map((x) => x.role)).toEqual(["llm"]);
  });

  it("says in words why the agent's run ended", () => {
    for (const [reason, words] of [
      ["agent_limit_reached", "The agent ran past its limits, so a cheaper mode answered."],
      ["agent_failed", "The agent could not finish, so a cheaper mode answered."],
      [
        "agent_loop_detected",
        "The agent kept repeating the same call, so a cheaper mode answered.",
      ],
    ] as const) {
      expect(modeSource({ ...HYBRID, fallback_reason: reason })).toBe(words);
    }
  });

  it("names the repository's instruction files in the agentic pipeline when guidance is on", () => {
    const r = { ...HYBRID, effective_mode: "agentic" as const, configured_roles: ["llm" as const] };
    expect(pipelineSteps({ ...r, repo_guidance: "notes" })[1]).toBe(
      "A folder's AGENTS.md / CLAUDE.md reaches it as an untrusted note when it opens the folder",
    );
    expect(pipelineSteps({ ...r, repo_guidance: "trusted" })[1]).toMatch(
      /root AGENTS.md \/ CLAUDE.md is part of its instructions/,
    );
    expect(pipelineSteps({ ...HYBRID, repo_guidance: "notes" })).toEqual(pipelineSteps(HYBRID));
  });

  it("marks a profile an override still names as not available", () => {
    expect(profileOptions(PROVIDERS as never, "gone")).toEqual([
      { value: "corp", note: "" },
      { value: "gone", note: " (not available)" },
    ]);
  });

  it("sends every setting back, and checks what needs no server", () => {
    const stored = {
      ...HYBRID,
      mode: "hybrid" as const,
      reranker: "tei:bge:v2",
      rerank_top_n: 8,
      budgets: { ...NO_BUDGETS, monthly_tokens: 1000 },
    };
    expect(bodyOf(retrievalDraftOf(stored))).toEqual({
      mode: "hybrid",
      ai_enabled: true,
      llm: null,
      judge: null,
      reranker: "tei:bge:v2",
      llm_thinking: null,
      judge_thinking: null,
      rerank_top_n: 8,
      rerank_with: null,
      repo_guidance: "off",
      budgets: { ...NO_BUDGETS, monthly_tokens: 1000 },
    });
    const bad = {
      ...retrievalDraftOf(stored),
      rerankTopN: "500",
      dailyTokens: "1.5",
      monthlyUsd: "-1",
    };
    const raised = { ...retrievalDraftOf(stored), dailyUsd: "5", monthlyUsd: "3" };
    expect(
      validateRetrieval(
        raised,
        { ...NO_BUDGETS, daily_usd: 2, monthly_usd: 2 },
        {
          ...NO_BUDGETS,
          daily_usd: 4,
        },
      ),
    ).toEqual({
      dailyUsd: "The instance allows a library at most 2 USD.", // raised past the stored 4
      monthlyUsd: "The instance allows a library at most 2 USD.", // none stored
    });
    expect(validateRetrieval(bad, stored.budget_ceilings)).toEqual({
      rerankTopN: "Enter a whole number from 1 to 200, or leave it empty.",
      dailyTokens: "Enter a whole number of tokens above 0, or leave it empty.",
      monthlyUsd: "Enter an amount above 0, or leave it empty.",
    });
  });

  it("maps a refused save to words", () => {
    const e = (code: string) =>
      new HttpError(422, "/v1/x", { error: code, detail: "the words", fields: [] });
    expect(explainRetrievalSave(e("mode_unavailable"))).toEqual({
      field: "mode",
      message: "the words",
    });
    expect(explainRetrievalSave(e("budget_above_instance")).message).toBe("the words");
    expect(explainRetrievalSave(e("provider_unsupported")).message).toBe("the words");
    expect(explainRetrievalSave(e("thinking_unsupported")).message).toBe("the words");
    expect(explainRetrievalSave(new TypeError("offline")).message).toMatch(
      /^Couldn't save the changes\. /,
    );
  });
});

describe("in Polish", () => {
  afterEach(() => resetPreferences());

  it("shows the effective pipeline and the form in Polish", async () => {
    setPreferences({ language: "pl" });
    serve(HYBRID);
    renderPage();
    const ai = within(
      (await screen.findByRole("heading", { name: "Wyszukiwanie i AI" })).closest(
        "section",
      ) as HTMLElement,
    );
    expect(await ai.findByTestId("effective-mode")).toHaveTextContent("Hybrydowe");
    expect(ai.getByText("Potok w użyciu")).toBeInTheDocument();
    expect(ai.getByText("Najlepszy tryb skonfigurowany w instancji.")).toBeInTheDocument();
    expect(ai.getByText("Wyszukiwanie wektorowe modelem embeddingów")).toBeInTheDocument();
    const mode = within(ai.getByRole("group", { name: "Tryb wyszukiwania" }));
    expect(mode.getByRole("radio", { name: "Najlepszy dostępny tryb" })).toBeChecked();
    expect(mode.getByRole("radio", { name: "Agentowe" })).toHaveAccessibleDescription(
      /Wymaga LLM$/,
    );
    expect(ai.getByLabelText("Używaj dostawców AI w tej bibliotece")).toBeChecked();
    expect(ai.getByText("Zaawansowane: modele, reranking i limity wydatków")).toBeInTheDocument();
    expect(ai.getByRole("button", { name: "Zapisz ustawienia AI" })).toBeInTheDocument();
    // The role names come from the shared AI labels, in the same language.
    const { roles } = aiLabels.pl;
    expect(await ai.findByText(roles.embedding)).toBeInTheDocument();
    expect(ai.getByLabelText(`Poziom myślenia (${roles.judge})`)).toBeInTheDocument();
    expect(ai.getByLabelText(`Profil (${roles.reranker})`)).toBeInTheDocument();
  });

  it("words limits, plurals and checks in Polish", () => {
    const ceilings = { ...NO_BUDGETS, daily_usd: 2.5, daily_tokens: 1000, monthly_tokens: 22 };
    expect(ceilingHint(ceilings, "daily_usd", "USD", undefined, "pl")).toBe(
      "Najwyżej 2,5 USD – to limit instancji.",
    );
    expect(ceilingHint(ceilings, "daily_tokens", "tokens", undefined, "pl")).toBe(
      "Najwyżej 1000 tokenów – to limit instancji.",
    );
    expect(ceilingHint(ceilings, "monthly_tokens", "tokens", undefined, "pl")).toBe(
      "Najwyżej 22 tokeny – to limit instancji.",
    );
    const draft = { ...retrievalDraftOf(HYBRID), dailyUsd: "3", rerankTopN: "0" };
    expect(validateRetrieval(draft, ceilings, undefined, "pl")).toEqual({
      dailyUsd: "Instancja pozwala bibliotece na najwyżej 2,5 USD.",
      rerankTopN: "Wpisz liczbę całkowitą od 1 do 200 albo zostaw puste pole.",
    });
    expect(
      pipelineSteps(
        { ...HYBRID, effective_reranker: "judge", effective_rerank_top_n: 32 },
        "pl",
      ).at(-1),
    ).toBe("Sędzia LLM ocenia 32 najlepszych w jednym wywołaniu i zmienia ich kolejność");
    expect(modeSource({ ...HYBRID, fallback_reason: "llm_rate_limited" }, "pl")).toBe(
      "Użyto trybu zapasowego (llm_rate_limited).",
    );
  });
});
