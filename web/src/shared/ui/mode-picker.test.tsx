import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_PREFERENCES } from "@/shared/config/preferences";
import { RETRIEVAL_MODES } from "@/shared/config/retrieval-modes";
import { setPreferences } from "@/shared/lib/preferences";
import { type ModeStatus, modeHelp, type RetrievalMode } from "@/shared/lib/retrieval-modes";
import { ModePicker } from "./mode-picker";

type Role = ModeStatus["missing_roles"][number];

const NEEDS: Record<RetrievalMode, readonly Role[]> = {
  bm25: [],
  vector: ["embedding"],
  hybrid: ["embedding"],
  hybrid_hyde: ["embedding", "llm"],
  agentic: ["llm"],
};

/** Every mode as the server describes it for an instance with these model roles. */
function statuses(roles: readonly Role[], allowed?: readonly RetrievalMode[]): ModeStatus[] {
  return RETRIEVAL_MODES.map((mode) => {
    const missing_roles = NEEDS[mode].filter((role) => !roles.includes(role));
    return {
      mode,
      available: missing_roles.length === 0,
      allowed: allowed === undefined || allowed.includes(mode),
      missing_roles,
      vector_store: true,
    };
  });
}

const INHERIT = { label: "The best mode available" };

afterEach(() => setPreferences(DEFAULT_PREFERENCES));

describe("ModePicker", () => {
  it("shows a mode that cannot run as disabled, with what it needs", () => {
    render(
      <ModePicker
        legend="Retrieval mode"
        modes={statuses([])}
        value=""
        onChange={() => {}}
        inherit={INHERIT}
      />,
    );

    const group = screen.getByRole("group", { name: "Retrieval mode" });
    const disabled = (name: string, reason: RegExp) => {
      const radio = within(group).getByRole("radio", { name });
      expect(radio).toHaveAttribute("aria-disabled", "true");
      expect(radio).toHaveAccessibleDescription(reason);
    };
    expect(within(group).getByRole("radio", { name: "BM25" })).not.toHaveAttribute("aria-disabled");
    disabled("Vector", /Needs an embedding model$/);
    disabled("Hybrid", /Needs an embedding model$/);
    disabled("Hybrid with HyDE", /Needs an embedding model and an LLM$/);
    disabled("Agentic", /Needs an LLM$/);
    // The reason is on the screen too, not only in the accessible description.
    expect(screen.getByText("Needs an LLM")).toBeVisible();
  });

  it("says when a mode runs but the account may not use it, and does not pick it", async () => {
    const onChange = vi.fn();
    render(
      <ModePicker
        legend="Retrieval mode"
        modes={statuses(["embedding", "llm"], ["bm25", "hybrid"])}
        value=""
        onChange={onChange}
        inherit={INHERIT}
      />,
    );

    const agentic = screen.getByRole("radio", { name: "Agentic" });
    expect(agentic).toHaveAccessibleDescription(/Not allowed for your account/);
    await userEvent.click(agentic);
    expect(onChange).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("radio", { name: "Hybrid" }));
    expect(onChange).toHaveBeenCalledWith("hybrid");
  });

  it("keeps a chosen mode that can no longer run checked, and lets it be given up", async () => {
    const onChange = vi.fn();
    render(
      <ModePicker
        legend="Retrieval mode"
        modes={statuses(["embedding"])}
        value="agentic"
        onChange={onChange}
        inherit={INHERIT}
      />,
    );

    const agentic = screen.getByRole("radio", { name: "Agentic" });
    expect(agentic).toBeChecked();
    expect(agentic).toHaveAccessibleDescription(/Needs an LLM/);
    await userEvent.click(screen.getByRole("radio", { name: "The best mode available" }));
    expect(onChange).toHaveBeenCalledWith("");
  });

  it("explains every mode in a popover that opens from the keyboard", async () => {
    render(
      <ModePicker
        legend="Retrieval mode"
        modes={statuses([])}
        value=""
        onChange={() => {}}
        inherit={INHERIT}
      />,
    );

    for (const mode of RETRIEVAL_MODES) {
      const text = modeHelp.en[mode];
      const about = screen.getByRole("button", { name: `About ${text.name}` });
      about.focus();
      await userEvent.keyboard("{Enter}");

      const card = await screen.findByRole("dialog");
      for (const [term, part] of [
        ["What it does", text.does],
        ["When it helps", text.helps],
        ["What it costs", text.costs],
        ["Benchmark", text.benchmark],
      ] as const) {
        expect(within(card).getByText(term).nextElementSibling).toHaveTextContent(part);
      }
      expect(within(card).getByRole("link", { name: /Recommended defaults/ })).toHaveAttribute(
        "href",
        "https://sircypkowskyy.github.io/ExactDocs/benchmark/defaults/",
      );
      expect(within(card).getByRole("link", { name: /Benchmark results/ })).toHaveAttribute(
        "href",
        "https://sircypkowskyy.github.io/ExactDocs/benchmark/retrieval/results/",
      );

      await userEvent.keyboard("{Escape}");
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(about).toHaveFocus();
    }
  });

  it("opens the explanation of a disabled mode with a tap", async () => {
    render(
      <ModePicker
        legend="Retrieval mode"
        modes={statuses([])}
        value=""
        onChange={() => {}}
        inherit={INHERIT}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "About Agentic" }));

    expect(await screen.findByRole("dialog")).toHaveTextContent(modeHelp.en.agentic.costs);
  });

  it("ticks several modes for a rule, in the modes' order, and keeps a locked one on", async () => {
    const onChange = vi.fn();
    render(
      <ModePicker
        multiple
        legend="Allowed modes"
        modes={statuses(["embedding"])}
        value={["hybrid"]}
        onChange={onChange}
        locked={{ bm25: "Always allowed" }}
      />,
    );

    const bm25 = screen.getByRole("checkbox", { name: "BM25" });
    expect(bm25).toBeChecked();
    expect(bm25).toHaveAccessibleDescription(/Always allowed/);
    await userEvent.click(bm25);
    expect(onChange).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("checkbox", { name: "Vector" }));
    expect(onChange).toHaveBeenLastCalledWith(["vector", "hybrid"]);
    await userEvent.click(screen.getByRole("checkbox", { name: "Hybrid" }));
    expect(onChange).toHaveBeenLastCalledWith([]);
    expect(screen.getByRole("checkbox", { name: "Agentic" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("shows the instance's mode without letting it be changed", async () => {
    const onChange = vi.fn();
    render(
      <ModePicker
        readOnly
        legend="Instance default"
        modes={statuses(["embedding"])}
        value="hybrid"
        onChange={onChange}
        inherit={INHERIT}
      />,
    );

    expect(screen.getByRole("radio", { name: "Hybrid" })).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: "BM25" }));
    expect(onChange).not.toHaveBeenCalled();
  });

  it("speaks Polish, reasons and explanations included", async () => {
    setPreferences({ ...DEFAULT_PREFERENCES, language: "pl" });
    render(
      <ModePicker
        legend="Tryb wyszukiwania"
        modes={statuses([])}
        value=""
        onChange={() => {}}
        inherit={{ label: "Najlepszy dostępny tryb" }}
      />,
    );

    expect(screen.getByRole("radio", { name: "Agentowe" })).toHaveAccessibleDescription(
      /Wymaga LLM/,
    );
    await userEvent.click(screen.getByRole("button", { name: "O trybie Hybrydowe" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent(modeHelp.pl.hybrid.benchmark);
  });
});
