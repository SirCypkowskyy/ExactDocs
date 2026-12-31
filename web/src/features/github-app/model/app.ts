import { PRIVATE_KEY_BLOCK } from "@/shared/config/credentials";
import { normalizeKey } from "@/shared/lib/credentials";
import { explainGitHubApp } from "@/shared/lib/github-app/refusals";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import { failureReason } from "@/shared/ui/states/failure";
import type { AppSetup } from "../api/github-app";
import { ACCOUNT, MANIFEST_FIELD } from "../constants";
import { messages } from "../messages";

/** The forms' boxes, as typed. The key lives in the form's state and its request only. */
interface AppDraft {
  clientId: string;
  key: string;
  address: string;
}

/** What is wrong, by box; the words never repeat the key. */
type AppErrors = Partial<Record<keyof AppDraft, string>>;

/** A GitHub is a scheme and a host: its path would be a repository's. */
function addressError(address: string, language: Language) {
  const t = messagesFor(messages, language).errors;
  const typed = address.trim();
  if (!URL.canParse(typed)) return t.address;
  const url = new URL(typed);
  const plain = url.pathname === "/" && !url.search && !url.hash && !url.username;
  return /^https?:$/.test(url.protocol) && plain ? undefined : t.address;
}

/** The checks of an existing app's details that need no server. */
export function validateApp(draft: AppDraft, language: Language = currentLanguage()): AppErrors {
  const t = messagesFor(messages, language).errors;
  const key = normalizeKey(draft.key);
  const keyError = !key ? t.noKey : PRIVATE_KEY_BLOCK.test(key) ? undefined : t.notKey;
  const address = addressError(draft.address, language);
  return {
    ...(!draft.clientId.trim() && { clientId: t.noClientId }),
    ...(keyError && { key: keyError }),
    ...(address && { address }),
  };
}

/** The boxes of the form that creates an app. */
export interface SetupDraft {
  account: string;
  address: string;
}

export function validateSetup(
  draft: SetupDraft,
  language: Language = currentLanguage(),
): Partial<Record<keyof SetupDraft, string>> {
  const t = messagesFor(messages, language).errors;
  const account = draft.account.trim();
  const address = addressError(draft.address, language);
  return {
    ...(account && !ACCOUNT.test(account) && { account: t.account }),
    ...(address && { address }),
  };
}

/** Why the app could not be connected, created or removed, in words. */
export function explainApp(error: unknown, language: Language = currentLanguage()): string {
  const t = messagesFor(messages, language).errors;
  if (error instanceof HttpError) {
    if (error.status === 401) return t.sessionEnded;
    if (error.status === 403) return t.adminsOnly;
    if (error.code === "invalid_github_app") return t.invalid;
    if (error.code === "github_app_refused") return t.refused;
    if (error.code === "github_app_read_only") return t.readOnly;
    if (error.code === "github_app_setup_failed") return t.setupFailed;
  }
  return explainGitHubApp(error, language)?.message ?? failureReason(error, language);
}

/** Why the app GitHub created was not connected; an answer the server can't even read is no answer. */
export function explainReturn(error: unknown, language: Language = currentLanguage()): string {
  const unreadable = error instanceof HttpError && error.code === "validation_error";
  return unreadable
    ? messagesFor(messages, language).errors.setupFailed
    : explainApp(error, language);
}

/** Leave for GitHub: it takes the manifest only as a form the browser posts. */
export function openOnGitHub({ action, manifest }: AppSetup) {
  const form = document.createElement("form");
  form.method = "post";
  form.action = action;
  const field = document.createElement("input");
  field.type = "hidden";
  field.name = MANIFEST_FIELD;
  field.value = JSON.stringify(manifest);
  form.append(field);
  document.body.append(form);
  form.submit();
  form.remove();
}
