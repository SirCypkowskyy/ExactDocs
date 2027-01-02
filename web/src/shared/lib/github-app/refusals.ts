import { HttpError } from "../http";
import { currentLanguage, defineMessages, type Language } from "../i18n";

/** Why the app could not read a repository, by the API's error code. */
const messages = defineMessages(
  {
    github_app_no_access:
      "The GitHub App has no access to this repository. Install it on the repository, then try again.",
    github_app_suspended:
      "The GitHub App is suspended on GitHub, so it can't read this repository. Unsuspend it there, then try again.",
    github_app_gone:
      "GitHub no longer has this server's GitHub App: it was deleted there. An admin connects another one.",
    github_app_refused:
      "GitHub refused the GitHub App's key. Ask whoever runs this server to check the app's client ID, its private key and the server's clock.",
    github_app_not_configured:
      "This server has no GitHub App any more. Connect one, or use an access token or a deploy key.",
    github_app_unreadable:
      "This server can't read its GitHub App any more: its secret key has changed. An admin connects the app again on the GitHub App page.",
    github_unavailable:
      "GitHub can't be reached, or it limits the GitHub App's requests. Try again in a moment.",
  },
  {
    github_app_no_access:
      "Aplikacja GitHub App nie ma dostępu do tego repozytorium. Zainstaluj ją w tym repozytorium, a potem spróbuj ponownie.",
    github_app_suspended:
      "Aplikacja GitHub App jest zawieszona na GitHubie, więc nie może odczytać tego repozytorium. Wznów ją tam, a potem spróbuj ponownie.",
    github_app_gone:
      "Na GitHubie nie ma już aplikacji GitHub App tego serwera: została tam usunięta. Administrator podłącza inną.",
    github_app_refused:
      "GitHub odrzucił klucz aplikacji GitHub App. Poproś osobę, która zarządza tym serwerem, o sprawdzenie identyfikatora klienta aplikacji, jej klucza prywatnego i zegara serwera.",
    github_app_not_configured:
      "Ten serwer nie ma już aplikacji GitHub App. Podłącz ją albo użyj tokenu dostępu lub klucza wdrożeniowego.",
    github_app_unreadable:
      "Ten serwer nie może już odczytać swojej aplikacji GitHub App: zmienił się jego klucz tajny. Administrator podłącza aplikację ponownie na stronie GitHub App.",
    github_unavailable:
      "Nie można połączyć się z GitHubem albo ogranicza on liczbę żądań aplikacji GitHub App. Spróbuj ponownie za chwilę.",
  },
);

/** A refusal of the app, in words. */
interface AppRefusal {
  message: string;
  /** Installing or unsuspending the app fixes it: link to its page on GitHub. */
  install: boolean;
}

/** What a refusal of the app says, or nothing when the error is about something else. */
export function explainGitHubApp(
  error: unknown,
  language: Language = currentLanguage(),
): AppRefusal | undefined {
  const t: Readonly<Partial<Record<string, string>>> = messages[language];
  const code = error instanceof HttpError ? error.code : undefined;
  const message = code && Object.hasOwn(t, code) ? t[code] : undefined;
  return message ? { message, install: lostAccess(code) } : undefined;
}

/**
 * Whether the way out of a refusal is where a library's access is put right. The app's key is an
 * instance admin's business: to anyone else the refusal itself has to say so.
 */
export function mendedInAccess(error: unknown, operator: boolean): boolean {
  const code = error instanceof HttpError ? error.code : undefined;
  if (code === "github_app_refused" || code === "github_app_unreadable") return operator;
  return lostAccess(code) || code === "github_app_gone" || code === "github_app_not_configured";
}

/** Whether an error code says that the app cannot read the repository (any more). */
export const lostAccess = (code: string | null | undefined) =>
  code === "github_app_no_access" || appSuspended(code);

/** Whether it says that this is because the app is suspended, not because it isn't installed. */
export const appSuspended = (code: string | null | undefined) => code === "github_app_suspended";
