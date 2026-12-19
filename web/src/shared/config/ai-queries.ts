import type { ThinkingLevel } from "@/shared/lib/ai-queries";

/** The thinking levels of the `llm` and `judge` roles, least first (#421). */
export const THINKING_LEVELS: readonly ThinkingLevel[] = [
  "minimal",
  "low",
  "medium",
  "high",
  "xhigh",
];
