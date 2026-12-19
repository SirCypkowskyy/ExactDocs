import type { Language } from "@/shared/lib/i18n";
import type { PasswordField } from "./model/password";

/** Where a link started on the Sign-in tab comes back to (with `?linked=` or `?link_error=`). */
export const LINK_RETURN_TO = "/account?tab=sign-in";

export const sessionKey = ["session"] as const;

export const FORM_ALERT_ID = "form-alert";

export const PROVIDERS_ALERT_ID = "providers-alert";

/** Codes after which the list on screen is out of date. */
export const STALE_CODES = new Set([
  "provider_linked",
  "unknown_provider",
  "provider_not_linked",
  "last_sign_in_method",
]);

const DATE_OPTIONS: Intl.DateTimeFormatOptions = {
  day: "numeric",
  month: "short",
  year: "numeric",
};

export const DATES: Record<Language, Intl.DateTimeFormat> = {
  en: new Intl.DateTimeFormat("en", DATE_OPTIONS),
  pl: new Intl.DateTimeFormat("pl", DATE_OPTIONS),
};

export const PASSWORD_ALERT_ID = "password-alert";

export const HIDDEN_PASSWORDS: Record<PasswordField, boolean> = {
  current: false,
  next: false,
  confirm: false,
};

export const PREFERENCES_PATH = "/v1/account/preferences";

export const SAVE_DELAY_MS = 500;

/** The three boxes of the form, in the order a person fills (and is sent back to) them. */
export const PASSWORD_FIELDS = ["current", "next", "confirm"] as const;

/** The codes a link can come back refused with (`?link_error=`), each with its own wording. */
export const LINK_ERRORS = [
  "identity_linked_elsewhere",
  "provider_linked",
  "not_allowed",
  "not_linked",
  "sign_in_failed",
  "sign_in_cancelled",
  "unauthenticated",
  "provider_unavailable",
] as const;

// Mirrors the backend's rules (identity/dtos/, identity/models.py); the server stays the authority.
export const MIN_PASSWORD_LENGTH = 12;

export const MAX_PASSWORD_LENGTH = 1024;

export const MAX_USERNAME_LENGTH = 64;
