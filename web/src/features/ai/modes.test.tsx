import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/shared/ui/tooltip";
import type { AccountRetrieval, ModeRule, ModeRules } from "./api/modes";
import { AccountModeSettings, ModesSection } from "./components/mode-settings";

type Status = ModeRules["modes"][number];

/** Every mode as the server describes it: what each lacks, and what the account may use. */
const statuses = (
  missing: Partial<Record<Status["mode"], Status["missing_roles"]>>,
  allowed?: readonly Status["mode"][],
): Status[] =>
  (["bm25", "vector", "hybrid", "hybrid_hyde", "agentic"] as const).map((mode) => ({
    mode,
    available: !missing[mode],
    allowed: allowed === undefined || allowed.includes(mode),
    missing_roles: missing[mode] ?? [],
    vector_store: true,
  }));

/** An instance with no embedding model and no LLM. */
const NO_MODELS = statuses({
  vector: ["embedding"],
  hybrid: ["embedding"],
  hybrid_hyde: ["embedding", "llm"],
  agentic: ["llm"],
});
/** An instance with an embedding model only. */
const EMBEDDING_ONLY = statuses({ hybrid_hyde: ["llm"], agentic: ["llm"] });

function serve(start: { own?: AccountRetrieval; rules?: ModeRules }) {
  const calls: { method: string; url: string; body?: unknown }[] = [];
  let own = start.own;
  let rules = start.rules;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      const path = url.replace(/^.*\/v1/, "");
      if (path === "/account/retrieval" && own) {
        if (method === "PUT") {
          if (!own.modes.find((m) => m.mode === body.mode)?.allowed && body.mode) {
            return Response.json(
              {
                error: "mode_not_allowed",
                detail: "retrieval mode 'agentic' is not allowed for your account",
              },
              { status: 403 },
            );
          }
          own = { ...own, mode: body.mode, effective_mode: body.mode ?? "bm25" };
        }
        return Response.json(own);
      }
      if (path.startsWith("/ai/mode-rules") && rules) {
        const same = (rule: ModeRule, kind: string | null, subject: string | null) =>
          rule.kind === kind && rule.subject === subject;
        if (method === "PUT") {
          const rule: ModeRule = { ...body, configured: false };
          const others = rules.rules.filter((r) => !same(r, rule.kind, rule.subject));
          rules = { ...rules, rules: [...others, rule] };
          return Response.json(rule);
        }
        if (method === "DELETE") {
          const query = new URL(url, "http://localhost").searchParams;
          const kept = rules.rules.filter((r) => !same(r, query.get("kind"), query.get("subject")));
          rules = { ...rules, rules: kept };
          return new Response(null, { status: 204 });
        }
        return Response.json(rules);
      }
      return new Response("{}", { status: 404 });
    }),
  );
  return calls;
}

function show(ui: React.ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>{ui}</TooltipProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

const OWN: AccountRetrieval = {
  mode: null,
  instance_mode: null,
  effective_mode: "bm25",
  fallback_reason: null,
  limited: true,
  modes: statuses({ hybrid_hyde: ["llm"], agentic: ["llm"] }, ["bm25", "hybrid"]),
};

describe("an account's own search mode", () => {
  it("picks a mode the account may use and saves it at once", async () => {
    const calls = serve({ own: OWN });
    show(<AccountModeSettings />);

    const group = within(await screen.findByRole("group", { name: "Your default mode" }));
    expect(group.getByRole("radio", { name: "No default of my own" })).toBeChecked();
    expect(screen.getByText("An operator limits which modes your account may use.")).toBeVisible();
    await userEvent.click(group.getByRole("radio", { name: "Hybrid" }));

    await waitFor(() => expect(group.getByRole("radio", { name: "Hybrid" })).toBeChecked());
    expect(calls.at(-1)).toMatchObject({ method: "PUT", body: { mode: "hybrid" } });
    expect(screen.getByRole("status")).toHaveTextContent("Your searches use Hybrid now");
  });

  it("shows what cannot be chosen and why, and clears the mode again", async () => {
    const calls = serve({ own: { ...OWN, mode: "hybrid", effective_mode: "hybrid" } });
    show(<AccountModeSettings />);

    const group = within(await screen.findByRole("group", { name: "Your default mode" }));
    expect(group.getByRole("radio", { name: "Vector" })).toHaveAccessibleDescription(
      /Not allowed for your account$/,
    );
    // What the server lacks is said first: nobody can use it, whatever the account may.
    expect(group.getByRole("radio", { name: "Agentic" })).toHaveAccessibleDescription(
      /Needs an LLM$/,
    );
    await userEvent.click(group.getByRole("radio", { name: "Vector" }));
    expect(calls.filter((c) => c.method === "PUT")).toEqual([]);

    await userEvent.click(group.getByRole("radio", { name: "No default of my own" }));

    await waitFor(() =>
      expect(group.getByRole("radio", { name: "No default of my own" })).toBeChecked(),
    );
    expect(calls.at(-1)).toMatchObject({ method: "PUT", body: { mode: null } });
  });
});

const RULES: ModeRules = {
  instance_mode: null,
  modes: EMBEDDING_ONLY,
  rules: [
    { kind: "role", subject: "user", modes: ["bm25"], configured: true },
    { kind: "group", subject: "corp:docs", modes: ["bm25", "hybrid"], configured: false },
  ],
};

describe("the AI page's retrieval modes", () => {
  it("shows every mode that cannot run as disabled, each with what it needs", async () => {
    serve({ rules: { ...RULES, modes: NO_MODELS, rules: [] } });
    show(<ModesSection />);

    const instance = within(await screen.findByRole("group", { name: "Instance default" }));
    expect(instance.getByRole("radio", { name: "The best mode available" })).toBeChecked();
    for (const [name, needs] of [
      ["Vector", /Needs an embedding model$/],
      ["Hybrid", /Needs an embedding model$/],
      ["Hybrid with HyDE", /Needs an embedding model and an LLM$/],
      ["Agentic", /Needs an LLM$/],
    ] as const) {
      const radio = instance.getByRole("radio", { name });
      expect(radio).toHaveAttribute("aria-disabled", "true");
      expect(radio).toHaveAccessibleDescription(needs);
    }
    expect(screen.getByText("No rule yet: every account may use every mode.")).toBeVisible();
    // The instance's mode is set in the configuration: shown, with its explanations, not changed.
    await userEvent.click(instance.getByRole("radio", { name: "BM25" }));
    expect(instance.getByRole("radio", { name: "The best mode available" })).toBeChecked();
    expect(instance.getByRole("button", { name: "About Agentic" })).toBeInTheDocument();
  });

  it("lists the rules, the configuration file's read-only", async () => {
    serve({ rules: RULES });
    show(<ModesSection />);

    const rows = within(await screen.findByRole("list", { name: "Mode rules" })).getAllByRole(
      "listitem",
    );
    expect(rows.map((row) => row.textContent)).toEqual([
      "RoleUser accountsConfiguration fileBM25",
      "Groupcorp:docsBM25, Hybrid",
    ]);
    expect(within(rows[0] as HTMLElement).queryByRole("button")).not.toBeInTheDocument();
    expect(
      within(rows[1] as HTMLElement).getByRole("button", { name: "Remove the rule of corp:docs" }),
    ).toBeInTheDocument();
  });

  it("adds a rule for a group with only the modes that can run", async () => {
    const calls = serve({ rules: { ...RULES, rules: [] } });
    show(<ModesSection />);

    await userEvent.click(await screen.findByRole("button", { name: "Add a rule" }));
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));
    expect(screen.getByLabelText("Group name")).toHaveAccessibleDescription(/Name the group\./);

    await userEvent.type(screen.getByLabelText("Group name"), "contractors");
    const allowed = within(screen.getByRole("group", { name: "Modes they may use" }));
    expect(allowed.getByRole("checkbox", { name: "BM25" })).toHaveAccessibleDescription(
      /Always allowed$/,
    );
    expect(allowed.getByRole("checkbox", { name: "Agentic" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await userEvent.click(allowed.getByRole("checkbox", { name: "Hybrid" }));
    await userEvent.click(screen.getByRole("button", { name: "Save rule" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
        kind: "group",
        subject: "contractors",
        modes: ["bm25", "hybrid"],
      }),
    );
    expect(await screen.findByRole("list", { name: "Mode rules" })).toHaveTextContent(
      "GroupcontractorsBM25, Hybrid",
    );
    expect(screen.queryByRole("button", { name: "Save rule" })).not.toBeInTheDocument();
  });

  it("removes a rule after a confirmation", async () => {
    const calls = serve({ rules: RULES });
    show(<ModesSection />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Remove the rule of corp:docs" }),
    );
    const dialog = within(await screen.findByRole("alertdialog"));
    expect(dialog.getByText("Remove the rule of corp:docs?")).toBeVisible();
    await userEvent.click(dialog.getByRole("button", { name: "Remove" }));

    await waitFor(() => expect(screen.queryByText("corp:docs")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "DELETE")?.url).toContain(
      "/ai/mode-rules?kind=group&subject=corp%3Adocs",
    );
  });
});
