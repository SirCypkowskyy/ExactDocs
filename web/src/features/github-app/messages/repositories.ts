import { defineMessages, plural } from "@/shared/lib/i18n";

/** What the apps read: under each app, and as the list beside an address box. */
export const repositoryMessages = defineMessages(
  {
    repositories: {
      loading: "Asking GitHub for the repositories",
      title: (n: number) =>
        plural.en(n, { one: "Reads # repository", other: "Reads # repositories" }),
      titleOf: (account: string, n: number) =>
        plural.en(n, {
          one: `Reads # repository of ${account}`,
          other: `Reads # repositories of ${account}`,
        }),
      change: "Add or remove on GitHub",
      changeHint:
        "Its repositories are chosen on GitHub. When you come back, the list here is up to date.",
      every: (account: string) =>
        `The app reads every repository of ${account}, those created later too. On GitHub you can choose only some.`,
      paused: "Suspended on GitHub",
      pausedHint: "Someone suspended the app there, so it reads nothing until it is resumed.",
      open: "Open library",
      add: "Add as a library",
      showAll: (n: number) => `Show all ${n}`,
      fewer: "Show fewer",
      unlisted: (n: number) =>
        plural.en(n, { one: "# more is on GitHub only.", other: "# more are on GitHub only." }),
      nowhere: "Not installed yet",
      nowhereHint: "Install it on GitHub and choose the repositories it should read.",
      twin: (account: string) =>
        `${account} has another app here. If that one reads what you need, remove this one.`,
      install: "Install on GitHub",
      gone: "GitHub no longer has this app: it was deleted there. Remove it here, and connect another one if its repositories are still needed.",
      refused: "GitHub refuses the app's key. Connect the app again with a new key, or remove it.",
    },
    picker: {
      open: "Or pick one that your GitHub App reads",
      label: "Repositories your GitHub Apps read",
      search: "Search repositories",
      loading: "Asking GitHub for the repositories",
      none: "No repository matches.",
      empty: "GitHub lists no repositories for your apps.",
      added: "Already a library",
      private: "Private",
      organization: "Organization",
      personal: "Personal account",
      missing: "Missing one?",
      manage: "Choose what the apps read",
    },
  },
  {
    repositories: {
      loading: "Pytanie GitHuba o repozytoria",
      title: (n) =>
        plural.pl(n, {
          one: "Czyta # repozytorium",
          few: "Czyta # repozytoria",
          many: "Czyta # repozytoriów",
        }),
      titleOf: (account, n) =>
        plural.pl(n, {
          one: `Czyta # repozytorium konta ${account}`,
          few: `Czyta # repozytoria konta ${account}`,
          many: `Czyta # repozytoriów konta ${account}`,
        }),
      change: "Dodaj lub odepnij na GitHubie",
      changeHint: "Repozytoria wybiera się na GitHubie. Po powrocie lista tutaj będzie aktualna.",
      every: (account) =>
        `Aplikacja czyta wszystkie repozytoria konta ${account}, także te utworzone później. Na GitHubie możesz wybrać tylko niektóre.`,
      paused: "Zawieszona na GitHubie",
      pausedHint: "Ktoś ją tam zawiesił, więc do czasu wznowienia niczego nie czyta.",
      open: "Otwórz bibliotekę",
      add: "Dodaj jako bibliotekę",
      showAll: (n) => `Pokaż wszystkie (${n})`,
      fewer: "Pokaż mniej",
      unlisted: (n) =>
        plural.pl(n, {
          one: "Jeszcze # jest widoczne tylko na GitHubie.",
          few: "Jeszcze # są widoczne tylko na GitHubie.",
          many: "Jeszcze # jest widocznych tylko na GitHubie.",
        }),
      nowhere: "Jeszcze nie zainstalowana",
      nowhereHint: "Zainstaluj ją na GitHubie i wybierz repozytoria, które ma czytać.",
      twin: (account) =>
        `${account} ma tu jeszcze inną aplikację. Jeśli tamta czyta to, czego potrzebujesz, usuń tę.`,
      install: "Zainstaluj na GitHubie",
      gone: "GitHub nie ma już tej aplikacji: została tam skasowana. Usuń ją tutaj, a jeśli jej repozytoria są nadal potrzebne, podłącz inną.",
      refused:
        "GitHub odrzuca klucz tej aplikacji. Podłącz ją ponownie z nowym kluczem albo ją usuń.",
    },
    picker: {
      open: "Lub wybierz z repozytoriów Twojej aplikacji GitHub App",
      label: "Repozytoria, które czytają Twoje aplikacje GitHub App",
      search: "Szukaj repozytorium",
      loading: "Pytanie GitHuba o repozytoria",
      none: "Żadne repozytorium nie pasuje.",
      empty: "GitHub nie podaje żadnych repozytoriów Twoich aplikacji.",
      added: "Jest już biblioteką",
      private: "Prywatne",
      organization: "Organizacja",
      personal: "Konto osobiste",
      missing: "Brakuje któregoś?",
      manage: "Wybierz, co czytają aplikacje",
    },
  },
);
