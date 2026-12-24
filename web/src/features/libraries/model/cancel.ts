import { HttpError } from "@/shared/lib/http";
import { failureReason } from "@/shared/ui/states/failure";
import type { progressMessages } from "../messages/progress";

type CancelMessages = (typeof progressMessages)["en"]["cancel"];

/** Why a cancel did not happen, in words (the jobs table's confirmation says the same). */
export function explainCancel(error: unknown, t: CancelMessages): string {
  if (error instanceof HttpError && error.status === 403) return t.forbidden;
  if (error instanceof HttpError && error.status === 409) return t.ended;
  return `${t.failed} ${failureReason(error)}`;
}
