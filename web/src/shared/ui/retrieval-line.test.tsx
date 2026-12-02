import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { resetPreferences, setPreferences } from "@/shared/lib/preferences";
import { RetrievalLine } from "./retrieval-line";

afterEach(() => resetPreferences());

describe("RetrievalLine", () => {
  it("names the mode, who chose it and each step with its model", () => {
    render(
      <RetrievalLine
        retrieval={{
          mode: "hybrid",
          source: "library",
          steps: [
            { step: "full_text" },
            { step: "vectors", model: "bge-small" },
            { step: "fusion" },
            { step: "rerank", model: "ms-marco" },
          ],
        }}
      />,
    );
    expect(screen.getByText(/How this search ran/)).toHaveTextContent(
      "How this search ran: hybrid · the library's setting · full-text → vectors (bge-small) → fusion → reranker (ms-marco)",
    );
  });

  it("says which mode was chosen and why a cheaper one answered", () => {
    render(
      <RetrievalLine
        retrieval={{
          mode: "bm25",
          source: "call",
          steps: [{ step: "full_text" }],
          wanted: "hybrid_hyde",
          fallback_reason: "llm_budget_reached",
        }}
      />,
    );
    expect(screen.getByText(/How this search ran/)).toHaveTextContent(
      "How this search ran: bm25 instead of hybrid_hyde (llm_budget_reached) · the mode this search asked for · full-text",
    );
  });

  it("speaks Polish", () => {
    setPreferences({ language: "pl" });
    render(
      <RetrievalLine
        retrieval={{
          mode: "agentic",
          source: "instance",
          steps: [{ step: "answer_cache" }, { step: "judge", model: "gpt" }],
        }}
      />,
    );
    expect(screen.getByText(/Jak przebiegło/)).toHaveTextContent(
      "Jak przebiegło to wyszukiwanie: agentic · ustawienie instancji · pamięć odpowiedzi → sędzia LLM (gpt)",
    );
  });
});
