import { queryOptions } from "@tanstack/react-query";
import { AI_KEY } from "@/shared/config/query-keys";
import type { components } from "@/shared/lib/api-schema";
import { getJson, sendJson } from "@/shared/lib/http";
import type { RetrievalMode } from "@/shared/lib/retrieval-modes";

export type AccountRetrieval = components["schemas"]["AccountRetrievalOut"];
export type ModeRules = components["schemas"]["ModeRulesOut"];
export type ModeRule = components["schemas"]["ModeRuleOut"];
export type ModeRuleKind = components["schemas"]["ModeRuleKind"];

/** The caller's own default mode and what its account may use; not under `AI_KEY` (any account). */
export const accountRetrievalQueryOptions = () =>
  queryOptions({
    queryKey: ["account", "retrieval"] as const,
    queryFn: ({ signal }) => getJson<AccountRetrieval>("/v1/account/retrieval", { signal }),
  });

/** Set (or clear, with null) the mode the caller's searches use when a call names none. */
export const setAccountMode = (mode: RetrievalMode | null) =>
  sendJson<AccountRetrieval>("PUT", "/v1/account/retrieval", { mode });

/** Which modes each account role and group may use, and each mode's state here (operators). */
export const modeRulesQueryOptions = () =>
  queryOptions({
    queryKey: [...AI_KEY, "mode-rules"] as const,
    queryFn: ({ signal }) => getJson<ModeRules>("/v1/ai/mode-rules", { signal }),
  });

/** Set the modes of a role or a group, replacing the rule it had. */
export const saveModeRule = (rule: Pick<ModeRule, "kind" | "subject" | "modes">) =>
  sendJson<ModeRule>("PUT", "/v1/ai/mode-rules", rule);

/** Remove a rule. The role or group goes in the query: a group's name may hold a slash. */
export const removeModeRule = (rule: Pick<ModeRule, "kind" | "subject">) =>
  sendJson<undefined>(
    "DELETE",
    `/v1/ai/mode-rules?${new URLSearchParams({ kind: rule.kind, subject: rule.subject })}`,
  );
