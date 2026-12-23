import { DAY_MS } from "@/shared/config/time";
import type { components } from "@/shared/lib/api-schema";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language } from "@/shared/lib/i18n";
import { failureReason } from "@/shared/ui/states/failure";
import { type EXPIRY_CHOICES, MAX_TOKENS } from "../constants";
import { messages } from "../messages";

export type Token = components["schemas"]["TokenSummary"];
export type TokenGrant = components["schemas"]["TokenGrant"];

export type ExpiryChoice = (typeof EXPIRY_CHOICES)[number];

/** The `expires_at` to send (UTC, in the future), or nothing for a token that never expires. */
export function expiresAt(choice: ExpiryChoice, now = Date.now()): string | undefined {
  return choice === "never" ? undefined : new Date(now + Number(choice) * DAY_MS).toISOString();
}

export function explainTokenError(error: unknown, language: Language = currentLanguage()): string {
  const t = messages[language].errors;
  if (!(error instanceof HttpError)) return failureReason(error, language);
  if (error.code === "too_many_tokens") return t.tooMany(MAX_TOKENS);
  if (error.status === 401) return t.sessionEnded;
  if (error.status === 422) return t.invalid;
  return failureReason(error, language);
}

/** The session cookie is gone: nothing here can work until the user signs in again. */
export const isSessionEnded = (error: unknown) =>
  error instanceof HttpError && error.status === 401;

/** Revoking a token that is already gone (another tab, a password reset) is the goal reached. */
export const isAlreadyGone = (error: unknown) => error instanceof HttpError && error.status === 404;
