import { NetworkError } from "@/shared/lib/async/network-error";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import { stateMessages } from "./messages";

/** Why a request failed and whose side it is on, in a sentence or two for the person reading. */
export function failureReason(error: unknown, language: Language = currentLanguage()): string {
  const t = messagesFor(stateMessages, language).failure;
  if (error instanceof NetworkError) return t.noAnswer;
  if (!(error instanceof HttpError)) return t.interface;
  // The API writes 4xx details for people; they stay as the server sent them.
  return error.status < 500 && error.code ? error.message : t.server(error.status);
}
