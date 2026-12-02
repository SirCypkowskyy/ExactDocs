import type { components } from "./api-schema";
import { defineMessages } from "./i18n";
import help from "./retrieval-mode-help.json";

export type RetrievalMode = components["schemas"]["RetrievalMode"];
/** One mode as a mode setting gets it from the server: can it run, and may this account use it. */
export type ModeStatus = components["schemas"]["ModeStatusOut"];

/** The modes in the order every picker lists them: the cheapest first. */
export const RETRIEVAL_MODES: readonly RetrievalMode[] = [
  "bm25",
  "vector",
  "hybrid",
  "hybrid_hyde",
  "agentic",
];

/**
 * What each mode does, when it helps, what it costs and what the benchmark recommends, in every
 * language of the UI. The one place these texts live (`retrieval-mode-help.json`, which a behave
 * scenario reads too): every mode picker shows them, so a number changes here and nowhere else.
 * The figures are those of docs/benchmark/defaults.md and docs/benchmark/retrieval/results.md.
 */
export const modeHelp = defineMessages(help.languages.en, help.languages.pl);

/** The documentation pages the explanations cite, as paths under the published docs. */
export const MODE_GUIDES = help.guides;

/** The words around the explanations: the parts' names, the links and why a mode is disabled. */
export const modeWords = defineMessages(
  {
    about: (mode: string) => `About ${mode}`,
    does: "What it does",
    helps: "When it helps",
    costs: "What it costs",
    benchmark: "Benchmark",
    defaults: "Recommended defaults",
    results: "Benchmark results",
    newTab: "(opens in a new tab)",
    alwaysAllowed: "Always allowed",
    needs: {
      embedding: "Needs an embedding model",
      llm: "Needs an LLM",
      both: "Needs an embedding model and an LLM",
    },
    noVectorStore: "The vector store can't be loaded",
    cantRun: "Can't run on this server",
    notAllowed: "Not allowed for your account",
  },
  {
    about: (mode) => `O trybie ${mode}`,
    does: "Co robi",
    helps: "Kiedy pomaga",
    costs: "Ile kosztuje",
    benchmark: "Benchmark",
    defaults: "Zalecane ustawienia domyślne",
    results: "Wyniki benchmarku",
    newTab: "(otwiera się w nowej karcie)",
    alwaysAllowed: "Zawsze dozwolony",
    needs: {
      embedding: "Wymaga modelu embeddingów",
      llm: "Wymaga LLM",
      both: "Wymaga modelu embeddingów i LLM",
    },
    noVectorStore: "Nie można wczytać magazynu wektorów",
    cantRun: "Nie działa na tym serwerze",
    notAllowed: "Niedozwolony dla Twojego konta",
  },
);

type Words = (typeof modeWords)["en"];

/**
 * Why a mode cannot be chosen, or `undefined` when it can. What the server lacks comes first: a
 * mode that cannot run is off for everyone, whatever the account may use.
 */
export function disabledReason(
  status: ModeStatus,
  words: Words,
  /** Why a mode with nothing missing still cannot run here ("AI is off for this library"). */
  offReason?: string,
): string | undefined {
  const missing = status.missing_roles;
  if (missing.includes("embedding") && missing.includes("llm")) return words.needs.both;
  if (missing.includes("embedding")) return words.needs.embedding;
  if (missing.includes("llm")) return words.needs.llm;
  if (!status.vector_store) return words.noVectorStore;
  if (!status.available) return offReason ?? words.cantRun;
  return status.allowed ? undefined : words.notAllowed;
}
