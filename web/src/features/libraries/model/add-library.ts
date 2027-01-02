import type { components } from "@/shared/lib/api-schema";
import {
  type CredentialKind,
  explainInvalidCredential,
  hostKeyChanged,
  refusedCredential,
} from "@/shared/lib/credentials";
import { explainGitHubApp } from "@/shared/lib/github-app/refusals";
import { HttpError } from "@/shared/lib/http";
import { currentLanguage, type Language } from "@/shared/lib/i18n";
import {
  filledRules,
  type TagRuleDraft,
  tagRuleHint,
  validatePatterns,
  validateRule,
} from "@/shared/lib/path-selection";
import { explained, type Failure } from "@/shared/ui/states/failure";
import { MAX_URL_LENGTH } from "../constants";
import { addMessages } from "../messages/add";

export type CheckedRepository = components["schemas"]["CheckedRepository"];

export type AddedLibrary = components["schemas"]["AddedLibrary"];

export type AddLibraryCommand = components["schemas"]["AddLibraryCommand"];

export type ProblemCode = components["schemas"]["ProblemCode"];

export type RepositoryPreview = components["schemas"]["RepositoryPreview"];

export type Context7 = components["schemas"]["Context7Out"];

export type PreviewCommand = components["schemas"]["PreviewRepositoryCommand"];

export type AddedVersion = components["schemas"]["AddedVersion"];

/** The app a repository is, or can be, read with, as GitHub has it now. */
export type AppPlace = components["schemas"]["AppInstallationOut"];

/** Where a failed request belongs in the form: next to the field it is about, else the alert. */
export type AddField = "url" | "credential" | "id" | "ref" | "paths" | "tags";

export interface AddProblem extends Failure {
  field?: AddField;
  /** The session is gone or the server is not set up: the way out is another page. */
  link?: { href: "/sign-in" | "/setup"; label: string };
  /** The library this repository already is (`/owner/repo`): the field links to it. */
  library?: string;
  /** Installing the GitHub App on the repository fixes it: link to the app's page on GitHub. */
  install?: boolean;
}

/** The refusals in the language the UI speaks; model code takes it from the component. */
const errorsIn = (language: Language) => addMessages[language].errors;

export function validateUrl(
  raw: string,
  language: Language = currentLanguage(),
): string | undefined {
  const t = errorsIn(language);
  const url = raw.trim();
  if (!url) return t.urlEmpty;
  if (url.length > MAX_URL_LENGTH) return t.urlTooLong;
  if (/\s/.test(url)) return t.urlSpaces;
  if (/^[a-z][a-z0-9+.-]*:\/\/[^/@]*@/i.test(url) && !/^ssh:\/\/git@/i.test(url)) {
    return t.urlCredentials;
  }
  if (!/^(https?:\/\/|ssh:\/\/|file:\/\/|[\w.-]+@[\w.-]+:)/i.test(url)) {
    return t.urlScheme;
  }
  return undefined;
}

export function validateLibraryId(
  raw: string,
  language: Language = currentLanguage(),
): string | undefined {
  if (!/^\/[^/\s]+\/[^/\s]+$/.test(raw.trim())) {
    return errorsIn(language).libraryIdForm;
  }
  return undefined;
}

const session = (error: HttpError, language: Language): AddProblem | undefined => {
  const t = errorsIn(language);
  if (error.status === 401) {
    return { message: t.sessionEnded, link: { href: "/sign-in", label: t.signIn } };
  }
  if (error.status === 403 && error.code === "setup_required") {
    return { message: t.noAdmin, link: { href: "/setup", label: t.setUp } };
  }
  if (error.status === 403) return { message: t.forbidden };
  return undefined;
};

/** A failure nothing below has better words for: what failed (when the page does not say it), and why. */
const generic: (what: string, error: unknown, language: Language) => AddProblem = explained;

/**
 * The address step: what to tell a person who pasted a URL that does not work. `sent` is the
 * kind of credential the request carried, if any: a refused login means something else then.
 * `offersApp`: the form lets the person choose the GitHub App for this address.
 */
export function explainCheckError(
  error: unknown,
  sent?: CredentialKind,
  language: Language = currentLanguage(),
  offersApp = false,
): AddProblem {
  const t = errorsIn(language);
  if (!(error instanceof HttpError)) return generic(t.checkFailed, error, language);
  const gone = session(error, language);
  if (gone) return gone;
  const app = explainGitHubApp(error, language);
  if (app) return { field: "credential", ...app };
  switch (error.code) {
    case "invalid_repository_url":
      return { field: "url", message: t.invalidUrl };
    case "not_a_git_repository":
      return { field: "url", message: t.notARepository };
    case "repository_auth_required":
      return sent
        ? { field: "credential", message: refusedCredential(sent, language) }
        : { field: "credential", message: offersApp ? t.authRequiredOrApp : t.authRequired };
    case "invalid_credential":
      return { field: "credential", message: explainInvalidCredential(error.message, language) };
    case "host_key_changed":
      return { message: hostKeyChanged(language) };
    case "repository_unreachable":
      return { field: "url", message: t.unreachable };
    case "git_not_installed":
      return { message: t.noGit };
    case "library_id_taken":
      // The check refuses before it reads anything: the ID this address proposes is in use.
      // Only the IDs collide; that library may come from another host, so say no more than that.
      return error.libraryId
        ? { field: "url", message: t.idTakenBy(error.libraryId), library: error.libraryId }
        : { field: "url", message: t.idTakenByRepository };
    default:
      return generic(t.checkFailed, error, language);
  }
}

/** The submit step. `failed` opens a failure without words of its own. */
export function explainAddError(
  error: unknown,
  ref: string | null,
  sent?: CredentialKind,
  language: Language = currentLanguage(),
  failed: string = errorsIn(language).addFailed,
): AddProblem {
  if (!(error instanceof HttpError)) return generic(failed, error, language);
  const gone = session(error, language);
  if (gone) return gone;
  const app = explainGitHubApp(error, language);
  if (app) return { field: "credential", ...app };
  const t = errorsIn(language);
  switch (error.code) {
    case "preview_busy":
      // The server is reading other repositories; say how long to wait when it did.
      return { message: t.busyReading(error.retryAfter) };
    case "library_id_taken":
      return { field: "id", message: t.idTaken };
    case "unknown_ref":
      return { field: "ref", message: ref ? t.unknownRef(ref) : t.noDefaultBranch };
    case "ambiguous_ref":
      return { field: "ref", message: t.ambiguousRef(ref ?? "") };
    case "invalid_path_pattern":
      return { field: "paths", message: t.invalidPath };
    case "invalid_tag":
      return { field: "tags", message: t.invalidTag(tagRuleHint(language)) };
    case "invalid_repository_url":
    case "not_a_git_repository":
    case "repository_unreachable":
      return { ...explainCheckError(error, undefined, language), field: "url" };
    case "repository_auth_required":
    case "invalid_credential":
    case "host_key_changed":
      return explainCheckError(error, sent, language);
    case "no_articles":
      return { field: "paths", message: t.noArticles };
    case "repository_too_large":
      // The server names the limit and the setting an admin raises: say it as it is (#694).
      return { message: error.message };
    default:
      return error.status === 422 ? { message: t.refused } : generic(failed, error, language);
  }
}

/** The checks that need no server: what is wrong with the form as it stands. */
export function validateForm(
  form: {
    libraryId: string;
    include: string;
    exclude: string;
    rules: readonly TagRuleDraft[];
  },
  language: Language = currentLanguage(),
) {
  const id = validateLibraryId(form.libraryId, language);
  const paths =
    validatePatterns(form.include, language) ?? validatePatterns(form.exclude, language);
  const badRule = filledRules(form.rules).some((r) => {
    const p = validateRule(r, language);
    return Boolean(p.pattern || p.tag);
  });
  return { id, paths, badRule, ok: !id && !paths && !badRule };
}

/** The preview step: the same refusals as an add (minus the ID), and a busy server. */
export function explainPreviewError(
  error: unknown,
  ref: string | null,
  sent?: CredentialKind,
  language: Language = currentLanguage(),
): AddProblem {
  if (error instanceof HttpError && error.code === "preview_busy") {
    return { message: errorsIn(language).busyPreviewing(error.retryAfter) };
  }
  return explainAddError(error, ref, sent, language, errorsIn(language).previewFailed);
}

/** Why an older version ticked in the preview was not queued, and whether trying again can help. */
export function explainOlderVersionError(
  error: unknown,
  tag: string,
  language: Language = currentLanguage(),
): { message: string; retry: boolean } {
  const t = errorsIn(language);
  if (error instanceof HttpError) {
    switch (error.code) {
      case "version_importing":
        return { message: t.importing, retry: false };
      case "version_exists":
        return { message: t.versionExists, retry: false };
      case "commit_already_imported": {
        // The server names the version: "commit … is already the version 'v1.4.0' of library …".
        const other = /the version ['"](.+?)['"] of library/.exec(error.message)?.[1];
        return { message: other ? t.sameCommitAs(other) : t.sameCommit, retry: false };
      }
    }
  }
  // Offline, a busy or failing server: worth another go. A refusal about the tag itself is not.
  const retry = !(error instanceof HttpError) || error.status >= 500 || error.status === 429;
  return { message: explainAddError(error, tag, undefined, language, "").message, retry };
}

/**
 * Whose repository a whole address names, and its name (`acme` and `payments` of
 * `https://host/acme/payments.git`); nothing for one that is not whole, or holds a secret.
 */
export function ownerAndName(url: string): { owner: string; name: string } | undefined {
  if (!URL.canParse(url.trim())) return undefined;
  const { pathname, username, password } = new URL(url.trim());
  const [owner, last] = pathname.split("/").filter(Boolean);
  const name = last?.replace(/\.git$/, "");
  return owner && name && !username && !password ? { owner, name } : undefined;
}
