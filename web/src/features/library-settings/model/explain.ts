import {
  type CredentialKind,
  explainInvalidCredential,
  hostKeyChanged,
  refusedCredential,
} from "@/shared/lib/credentials";
import { explainGitHubApp } from "@/shared/lib/github-app/refusals";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language, messagesFor } from "@/shared/lib/i18n";
import { tagRuleHint } from "@/shared/lib/path-selection";
import { explained, failureReason } from "@/shared/ui/states/failure";
import { SYNC_SECTION } from "../constants";
import { errorMessages } from "../messages/errors";
import type { Problem } from "./settings";

/* Why a request of the settings page failed, in words, and the field or section it belongs to. */

type Errors = (typeof errorMessages)[Language];

type FailedWhat = Exclude<keyof Errors["failed"], "remove">;

const session = (error: HttpError, m: Errors): Problem | undefined => {
  if (error.status === 401) {
    return { message: m.sessionEnded, link: { href: "/sign-in", label: m.signIn } };
  }
  if (error.status === 403 && error.code === "setup_required") {
    return { message: m.noAdmin, link: { href: "/setup", label: m.setUp } };
  }
  if (error.status === 403) return { message: m.notAllowed };
  return undefined;
};

/** A failure without words of its own: what failed, and why. */
const fail = (what: FailedWhat, error: unknown, language: Language): Problem =>
  explained(errorMessages[language].failed[what], error, language);

export function explainSave(error: unknown, language: Language = currentLanguage()): Problem {
  const m = messagesFor(errorMessages, language);
  if (!(error instanceof HttpError)) return fail("save", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  if (error.status === 404) return { message: m.gone };
  if (error.status === 422) {
    const field = error.fields
      .flatMap((f) => f.loc)
      .find((l) => l === "title" || l === "description");
    return field === "title" || field === "description"
      ? { field, message: error.fields[0]?.msg ?? m.refusedValue }
      : { message: m.refusedForm };
  }
  return fail("save", error, language);
}

/** The profiles an override may name could not be read. */
export function explainProfilesError(
  error: unknown,
  language: Language = currentLanguage(),
): string {
  const m = messagesFor(errorMessages, language);
  const refused = error instanceof HttpError ? session(error, m)?.message : undefined;
  return m.profiles(refused ?? failureReason(error, language));
}

/** A refused retrieval save: a mode that can't run, a profile that's gone, a budget too high. */
export function explainRetrievalSave(
  error: unknown,
  language: Language = currentLanguage(),
): Problem {
  const m = messagesFor(errorMessages, language);
  if (!(error instanceof HttpError)) return fail("save", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  switch (error.code) {
    case "mode_unavailable":
      return { field: "mode", message: error.message };
    case "unknown_provider":
    case "provider_unsupported":
    case "invalid_model":
    case "budget_above_instance":
    case "thinking_unsupported":
      return { message: error.message };
    case "not_found":
      return { message: m.gone };
  }
  return error.status === 422 ? { message: m.refusedForm } : fail("save", error, language);
}

/** Why the library was not switched to the GitHub App. Nothing is changed after a refusal. */
export function explainSwitch(error: unknown, language: Language = currentLanguage()): Problem {
  const m = messagesFor(errorMessages, language);
  if (!(error instanceof HttpError)) return fail("access", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  if (error.status === 404) return { message: m.gone };
  return explainGitHubApp(error, language) ?? fail("access", error, language);
}

/** `sent`: the kind of token or key the request carried to replace the stored one, if any. */
export function explainAddVersion(
  error: unknown,
  ref: string,
  sent?: CredentialKind,
  language: Language = currentLanguage(),
): Problem {
  const m = messagesFor(errorMessages, language);
  const a = m.addVersion;
  if (!(error instanceof HttpError)) return fail("addVersion", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  const app = explainGitHubApp(error, language);
  // While no app reads this library, a token or key does as well: ask for one here. Only an outage
  // passes by itself.
  if (app) return error.code === "github_unavailable" ? app : { field: "credential", ...app };
  switch (error.code) {
    case "not_found":
      return { message: m.gone };
    case "version_exists":
      return {
        field: "ref",
        message: a.exists(ref),
        jump: { href: SYNC_SECTION, label: a.resyncBranches },
      };
    case "version_importing":
      return { field: "ref", message: a.importing(ref) };
    case "commit_already_imported":
      return {
        field: "ref",
        message: a.sameText(
          error.message.startsWith("Request to") ? a.commitImported : error.message,
        ),
      };
    case "unknown_ref":
      return { field: "ref", message: a.unknownRef(ref) };
    case "ambiguous_ref":
      return { field: "ref", message: a.ambiguousRef(ref) };
    case "credentials_required":
      return { field: "credential", message: a.credentialsUnreadable };
    case "repository_auth_required":
      return {
        field: "credential",
        message: sent ? refusedCredential(sent, language) : a.authRequired,
      };
    case "invalid_credential":
      return { field: "credential", message: explainInvalidCredential(error.message, language) };
    case "host_key_changed":
      return { message: hostKeyChanged(language) };
    default:
      return error.status === 422 ? { message: a.refused } : fail("addVersion", error, language);
  }
}

export function explainSync(error: unknown, language: Language = currentLanguage()): Problem {
  const m = messagesFor(errorMessages, language);
  if (!(error instanceof HttpError)) return fail("sync", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  if (error.status === 404) return { message: m.gone };
  if (error.status === 409) return { tone: "info", message: m.sync.stillImporting };
  const app = explainGitHubApp(error, language);
  if (app) return { ...app, message: `${app.message} ${m.sync.kept}` };
  if (error.status === 422 && error.code === "auth_failed") return { message: m.sync.authFailed };
  if (error.status === 422 && error.code === "host_key_changed") {
    return { message: m.sync.hostKeyChanged };
  }
  return error.status === 422 ? { message: m.sync.unreadable } : fail("sync", error, language);
}

/** Why confirming a moved tag did not queue its re-import. */
export function explainReimport(error: unknown, language: Language = currentLanguage()): Problem {
  const m = messagesFor(errorMessages, language);
  const r = m.reimport;
  if (!(error instanceof HttpError)) return fail("reimport", error, language);
  const gone = session(error, m) ?? explainGitHubApp(error, language);
  if (gone) return gone;
  switch (error.code) {
    case "not_found":
      return { final: true, message: r.versionGone };
    case "tag_not_moved":
      return { tone: "info", final: true, message: r.tagNotMoved };
    case "version_importing":
      return { tone: "info", message: r.importing };
    case "ref_deleted":
      return { final: true, message: r.tagDeleted };
    case "not_a_tag":
      return { final: true, message: r.notATag };
    case "host_key_changed":
      return { message: r.hostKeyChanged };
    case "credentials_required":
    case "repository_auth_required":
      return { message: r.credentials };
    default:
      return error.status === 422 ? { message: r.unreadable } : fail("reimport", error, language);
  }
}

/** `what` is “version v1.3.0” or “this library”, in the same language (`remove` in the errors). */
export function explainRemove(
  error: unknown,
  what: string,
  language: Language = currentLanguage(),
): Problem {
  const m = messagesFor(errorMessages, language);
  const failure = explained(m.failed.remove(what), error, language);
  if (!(error instanceof HttpError)) return failure;
  if (error.code === "import_in_progress") return { message: m.remove.importRunning(what) };
  return session(error, m) ?? failure;
}

/** Removed elsewhere already: the row should go either way. */
export const isAlreadyGone = (error: unknown) => error instanceof HttpError && error.status === 404;

/** Why the paths and tag rules were not saved. Nothing is stored after a refusal. */
export function explainSettings(error: unknown, language: Language = currentLanguage()): Problem {
  const m = messagesFor(errorMessages, language);
  if (!(error instanceof HttpError)) return fail("save", error, language);
  const gone = session(error, m);
  if (gone) return gone;
  switch (error.code) {
    case "not_found":
      return { message: m.gone };
    case "invalid_path_pattern":
      return { field: "paths", message: m.settings.invalidPath };
    case "invalid_tag":
      return { field: "tags", message: m.settings.invalidTag(tagRuleHint(language)) };
    default:
      return error.status === 422 ? { message: m.settings.refused } : fail("save", error, language);
  }
}
