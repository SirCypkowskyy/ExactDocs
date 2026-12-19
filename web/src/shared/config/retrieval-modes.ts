import help from "@/shared/lib/retrieval-mode-help.json";
import type { RetrievalMode } from "@/shared/lib/retrieval-modes";

/** The modes in the order every picker lists them: the cheapest first. */
export const RETRIEVAL_MODES: readonly RetrievalMode[] = [
  "bm25",
  "vector",
  "hybrid",
  "hybrid_hyde",
  "agentic",
];

/** The documentation pages the explanations cite, as paths under the published docs. */
export const MODE_GUIDES = help.guides;
