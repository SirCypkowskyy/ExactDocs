import { defineMessages } from "@/shared/lib/i18n";

/** The steps to a repository read with a GitHub App: in the add form, and on a library's page. */
export const appStepsMessages = defineMessages(
  {
    appSteps: {
      label: "Reading it with the GitHub App",
      connect: {
        title: "Connect the app",
        hint: "Once for all repositories of their owner.",
        done: "Connected.",
        another: (owner: string) => `Repositories of ${owner} need an app of their own.`,
        deleted: (app: string) => `${app} was deleted on GitHub. Connect another.`,
        refused: (app: string) => `GitHub refuses the key of ${app}. Connect it again, or another.`,
        unreadable:
          "This server's secret key has changed, so it can't read its app. Connect it again.",
      },
      install: {
        title: "Install it",
        hint: (repository: string) => `Pick ${repository} on GitHub.`,
        anyHint: "Pick the repository on GitHub.",
        asking: "Asking GitHub whether it is there…",
        missing: "It isn't installed there.",
        paused: "It is suspended there, so it reads nothing. Unsuspend it on GitHub.",
        resume: "Unsuspend on GitHub",
        unknown: "GitHub can't say right now whether it is installed there. The check will tell.",
        button: "Install on GitHub",
        done: "Installed on this repository.",
      },
      check: {
        title: "Check",
        hint: "Choose “Check repository” below.",
        done: "ExactDocs can read it.",
      },
    },
    restore: {
      lost: "New commits can't be read. Every version keeps what it served.",
      stuck:
        "The app is installed on this repository, but GitHub still refused it. Check on GitHub that it has the permission Contents: Read-only, and that no request for it waits for approval. Then re-sync.",
      toGitHub: "Open the app on GitHub",
      sync: "Re-sync",
      syncHint: "Import what changed meanwhile.",
      syncNow: "Re-sync now",
    },
  },
  {
    appSteps: {
      label: "Odczyt za pomocą aplikacji GitHub App",
      connect: {
        title: "Podłącz aplikację",
        hint: "Raz dla wszystkich repozytoriów ich właściciela.",
        done: "Podłączona.",
        another: (owner) => `Repozytoria ${owner} potrzebują osobnej aplikacji.`,
        deleted: (app) => `Aplikację ${app} usunięto na GitHubie. Podłącz inną.`,
        refused: (app) =>
          `GitHub odrzuca klucz aplikacji ${app}. Podłącz ją ponownie albo podłącz inną.`,
        unreadable:
          "Zmienił się klucz tajny tego serwera, więc nie może on odczytać swojej aplikacji. Podłącz ją ponownie.",
      },
      install: {
        title: "Zainstaluj ją",
        hint: (repository) => `Wskaż na GitHubie ${repository}.`,
        anyHint: "Wskaż repozytorium na GitHubie.",
        asking: "Pytanie GitHuba, czy już tam jest…",
        missing: "Nie jest tam zainstalowana.",
        paused: "Jest tam zawieszona, więc niczego nie odczytuje. Wznów ją na GitHubie.",
        resume: "Wznów na GitHubie",
        unknown:
          "GitHub nie może teraz powiedzieć, czy jest tam zainstalowana. Okaże się to przy sprawdzeniu.",
        button: "Zainstaluj na GitHubie",
        done: "Zainstalowana w tym repozytorium.",
      },
      check: {
        title: "Sprawdź",
        hint: "Wybierz poniżej „Sprawdź repozytorium”.",
        done: "ExactDocs może je odczytać.",
      },
    },
    restore: {
      lost: "Nie można odczytać nowych commitów. Każda wersja nadal udostępnia to, co dotąd.",
      stuck:
        "Aplikacja jest zainstalowana w tym repozytorium, ale GitHub nadal jej odmówił. Sprawdź na GitHubie, czy ma uprawnienie Contents: Read-only i czy prośba o nie nie czeka na zatwierdzenie. Potem zsynchronizuj.",
      toGitHub: "Otwórz aplikację na GitHubie",
      sync: "Zsynchronizuj",
      syncHint: "Zaimportuj to, co się w tym czasie zmieniło.",
      syncNow: "Synchronizuj teraz",
    },
  },
);
