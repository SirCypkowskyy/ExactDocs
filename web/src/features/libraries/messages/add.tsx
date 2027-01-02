import type { ReactNode } from "react";
import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";
import { refusalMessages } from "./refusals";

/** Strings of the add-library flow: the form, its steps, the file preview, and its refusals. */

export const addMessages = defineMessages(
  {
    title: "Add a library",
    importTitle: "Import",
    description:
      "Point ExactDocs at a git repository with Markdown docs. It imports one version at a time, exactly as it was.",
    importDescription: "Reading the repository and indexing its documents.",
    backToList: "Libraries",
    addLibrary: "Add library",
    checkRepository: "Check repository",
    steps: {
      label: "Steps",
      stepOf: (step: number, total: number) => `Step ${step} of ${total}: `,
      done: " (done)",
      failed: " (failed)",
      cancelled: " (cancelled)",
      check: { label: "Check repository", hint: "Is it reachable?" },
      choose: { label: "Choose version", hint: "Branch, tag or commit" },
      files: { label: "Choose files", hint: "Optional" },
      import: { label: "Import", hint: "Reads and indexes it" },
    },
    address: {
      label: "Repository address",
      hint: "A git repository with Markdown docs.",
      openLibrary: (id: string) => `Open ${id}`,
      takenLost: "No GitHub App reads it any more.",
      restoreAccess: "Restore its access",
      hosts: {
        github: "GitHub",
        gitlab: "GitLab",
        bitbucket: "Bitbucket",
        gitea: "Gitea",
        git: "a git server",
      },
      foundOn: (host: string) => `Found on ${host}.`,
      defaultBranch: (branch: string) => `Default branch is ${branch}.`,
      noDefaultBranch: "It has no default branch, so choose one below.",
      hostKeyTitle: "SSH host key of the server",
      hostKeyHint:
        "Compare it with the fingerprint your git host publishes before you add the library. If they differ, don't add it: someone may be in the middle.",
      private: "This repository is private",
      way: "How ExactDocs reads it",
      githubApp: "GitHub App",
      githubAppHint:
        "Nothing to paste, and nothing that expires. It reads only the repositories it is installed on.",
      connectFirst: "Connect the GitHub App below first, or choose an access token.",
      accessToken: "Access token",
      accessTokenHint:
        "You paste a token that can read this repository, and renew it when it expires.",
      privateNeedsAddress:
        "A private repository needs an https:// address (with an access token) or an ssh:// or git@host:path address (with a deploy key).",
      credentialNeedsAddress:
        "A token needs an https:// address, and a deploy key an ssh:// or git@host:path address.",
    },
    libraryId: {
      label: "Library ID",
      hint: "How agents refer to this library, as /owner/repo.",
    },
    added: {
      toast: (id: string) => `Added ${id}`,
      description: (ref: string) => `Importing ${ref} now. You can leave this page.`,
    },
    advanced: {
      summary: "Choose files and tags",
    },
    preview: {
      button: "Preview",
      hint: "See which files this version and these paths take, before importing.",
      selectionHint: (version: ReactNode): ReactNode =>
        version ? (
          <>See which files these paths take in {version}, before saving.</>
        ) : (
          "See which files these paths take in the default branch, before saving."
        ),
      filesToImport: "Files to import",
      filesTaken: "Files these paths take",
      commit: " commit",
      stale: "The form changed since this preview. Preview again to see the files it takes now.",
      matchingFiles: "Matching files",
      noneMatch: "No Markdown files match.",
      filesMatch: (n: number) => plural.en(n, { one: "# file matches.", other: "# files match." }),
      firstListed: (n: number) => `The first ${formatNumber(n, "en")} are listed.`,
      context7: {
        found: "This repository has a context7.json.",
        ignored: "This repository's context7.json is ignored.",
        title: "Title:",
        description: "Description:",
        prefilled:
          "Its paths are filled in under “Choose files and tags”. Change them if you like.",
        rules: (n: number) =>
          plural.en(n, {
            one: "Its rule is shown to agents with every answer.",
            other: "Its # rules are shown to agents with every answer.",
          }),
      },
      older: {
        legend: "Also import older versions",
        hint: "The repository's context7.json offers these tags. Each one ticked is imported after the library is added.",
        title: "Older versions",
        retry: (tag: string) => `Try again to import ${tag}`,
        waiting: "Waiting to be queued",
        notQueued: (why: string) => `Not queued. ${why}`,
      },
    },
    ...refusalMessages.en,
    skipReasons: {
      binary: "Binary files",
      too_large: "Over the size limit (2 MiB)",
      undecodable: "Not readable as text",
      not_a_file: "Not regular files (symlinks)",
      unreadable: "Couldn't be read",
      bad_file_name: "File names that aren't valid UTF-8",
      unparsable: "Couldn't be parsed or split into chunks",
      other: "Skipped",
    },
  },
  {
    title: "Dodaj bibliotekę",
    importTitle: "Import",
    description:
      "Wskaż ExactDocs repozytorium git z dokumentacją w formacie Markdown. Każda wersja jest importowana osobno, dokładnie w takim stanie, w jakim była.",
    importDescription: "Odczytywanie repozytorium i indeksowanie jego dokumentów.",
    backToList: "Biblioteki",
    addLibrary: "Dodaj bibliotekę",
    checkRepository: "Sprawdź repozytorium",
    steps: {
      label: "Kroki",
      stepOf: (step, total) => `Krok ${step} z ${total}: `,
      done: " (ukończono)",
      failed: " (błąd)",
      cancelled: " (anulowano)",
      check: { label: "Sprawdzenie repozytorium", hint: "Czy jest dostępne?" },
      choose: { label: "Wybór wersji", hint: "Gałąź, tag lub commit" },
      files: { label: "Wybór plików", hint: "Opcjonalnie" },
      import: { label: "Import", hint: "Odczyt i indeksowanie" },
    },
    address: {
      label: "Adres repozytorium",
      hint: "Repozytorium git z dokumentacją w formacie Markdown.",
      openLibrary: (id) => `Otwórz ${id}`,
      takenLost: "Nie odczytuje jej już żadna aplikacja GitHub App.",
      restoreAccess: "Przywróć dostęp",
      hosts: {
        github: "GitHubie",
        gitlab: "GitLabie",
        bitbucket: "Bitbuckecie",
        gitea: "serwerze Gitea",
        git: "serwerze git",
      },
      foundOn: (host) => `Znaleziono na ${host}.`,
      defaultBranch: (branch) => `Domyślna gałąź to ${branch}.`,
      noDefaultBranch: "Nie ma domyślnej gałęzi, więc wybierz ją poniżej.",
      hostKeyTitle: "Klucz hosta SSH serwera",
      hostKeyHint:
        "Zanim dodasz bibliotekę, porównaj go z odciskiem klucza publikowanym przez Twój serwis git. Jeśli się różnią, nie dodawaj jej: ktoś może przechwytywać połączenie.",
      private: "To repozytorium jest prywatne",
      way: "Jak ExactDocs je odczytuje",
      githubApp: "GitHub App",
      githubAppHint:
        "Niczego nie wklejasz i nic nie wygasa. Aplikacja czyta tylko repozytoria, w których jest zainstalowana.",
      connectFirst: "Najpierw podłącz poniżej aplikację GitHub App albo wybierz token dostępu.",
      accessToken: "Token dostępu",
      accessTokenHint:
        "Wklejasz token z prawem odczytu tego repozytorium i odnawiasz go, gdy wygaśnie.",
      privateNeedsAddress:
        "Prywatne repozytorium wymaga adresu https:// (z tokenem dostępu) albo adresu ssh:// lub git@host:path (z kluczem wdrożeniowym).",
      credentialNeedsAddress:
        "Token wymaga adresu https://, a klucz wdrożeniowy adresu ssh:// lub git@host:path.",
    },
    libraryId: {
      label: "Identyfikator biblioteki",
      hint: "Nazwa, pod którą agenci odwołują się do tej biblioteki, w postaci /owner/repo.",
    },
    added: {
      toast: (id) => `Dodano ${id}`,
      description: (ref) => `Trwa import ${ref}. Możesz opuścić tę stronę.`,
    },
    advanced: {
      summary: "Wybierz pliki i tagi",
    },
    preview: {
      button: "Pokaż podgląd",
      hint: "Sprawdź przed importem, które pliki obejmują ta wersja i te ścieżki.",
      selectionHint: (version) =>
        version ? (
          <>Sprawdź przed zapisaniem, które pliki obejmują te ścieżki w wersji {version}.</>
        ) : (
          "Sprawdź przed zapisaniem, które pliki obejmują te ścieżki w domyślnej gałęzi."
        ),
      filesToImport: "Pliki do zaimportowania",
      filesTaken: "Pliki objęte tymi ścieżkami",
      commit: " commit",
      stale:
        "Formularz zmienił się od tego podglądu. Pokaż podgląd ponownie, aby zobaczyć, które pliki obejmuje teraz.",
      matchingFiles: "Pasujące pliki",
      noneMatch: "Żaden plik Markdown nie pasuje.",
      filesMatch: (n) =>
        plural.pl(n, { one: "# plik pasuje.", few: "# pliki pasują.", many: "# plików pasuje." }),
      firstListed: (n) =>
        plural.pl(n, {
          one: "Wyświetlono pierwszy z nich.",
          few: "Wyświetlono pierwsze #.",
          many: "Wyświetlono pierwszych #.",
        }),
      context7: {
        found: "To repozytorium ma plik context7.json.",
        ignored: "Plik context7.json tego repozytorium jest pomijany.",
        title: "Tytuł:",
        description: "Opis:",
        prefilled: "Jego ścieżki wpisano w sekcji „Wybierz pliki i tagi”. Możesz je zmienić.",
        rules: (n) =>
          plural.pl(n, {
            one: "Jego reguła jest pokazywana agentom przy każdej odpowiedzi.",
            few: "Jego # reguły są pokazywane agentom przy każdej odpowiedzi.",
            many: "Jego # reguł jest pokazywanych agentom przy każdej odpowiedzi.",
          }),
      },
      older: {
        legend: "Zaimportuj też starsze wersje",
        hint: "Plik context7.json repozytorium proponuje te tagi. Każdy zaznaczony zostanie zaimportowany po dodaniu biblioteki.",
        title: "Starsze wersje",
        retry: (tag) => `Spróbuj ponownie zaimportować ${tag}`,
        waiting: "Czeka na dodanie do kolejki",
        notQueued: (why) => `Nie dodano do kolejki. ${why}`,
      },
    },
    ...refusalMessages.pl,
    skipReasons: {
      binary: "Pliki binarne",
      too_large: "Przekraczają limit rozmiaru (2 MiB)",
      undecodable: "Nie dają się odczytać jako tekst",
      not_a_file: "Nie są zwykłymi plikami (dowiązania symboliczne)",
      unreadable: "Nie udało się ich odczytać",
      bad_file_name: "Nazwy plików niebędące poprawnym UTF-8",
      unparsable: "Nie udało się ich przetworzyć ani podzielić na fragmenty",
      other: "Pominięte",
    },
  },
);
