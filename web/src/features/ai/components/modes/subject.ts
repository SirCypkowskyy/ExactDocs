import type { RetrievalMode } from "@/shared/lib/retrieval-modes";
import type { ModeRule, ModeRuleKind } from "../../api/modes";
import type { messages } from "../../messages";

/* Who or what a mode rule is for, in the form and in words. */

export type Draft = { kind: ModeRuleKind; subject: string; modes: RetrievalMode[] };

type Words = (typeof messages)["en"]["modes"];

/** A rule's role or group as people read it: a role by its name, a group as it is stored. */
export const subjectName = (rule: Pick<ModeRule, "kind" | "subject">, t: Words) =>
  rule.kind === "role" && (rule.subject === "user" || rule.subject === "admin")
    ? t.roleNames[rule.subject]
    : rule.subject;
