import { defineMessages } from "@/shared/lib/i18n";

/** The Repository access section: what the library's repository is read with, and the switch. */
export const accessMessages = defineMessages(
  {
    description: "What ExactDocs reads the repository with. A stored token or key is never shown.",
    /** The kinds of access, by the API's `credential`; `public` and `unreadable` have none. */
    readWith: {
      public: "The repository is public: nothing is needed to read it.",
      github_app: "Read with the GitHub App. No token or key is stored.",
      token: "Read with an access token, stored encrypted.",
      ssh_key: "Read with a deploy key, stored encrypted.",
      unreadable:
        "A token or key is stored, but it can't be read any more (the server's secret key changed).",
    },
    lost: "The GitHub App has lost access to this repository, so new commits can't be read. Every version keeps what it served. Install the app on the repository again, then re-sync.",
    gone: "New commits can't be read. Every version keeps what it served.",
    suspended:
      "The GitHub App is suspended for this repository, so new commits can't be read. Every version keeps what it served.",
    toSync: "Go to Re-sync",
    switch: "Use the GitHub App…",
    confirm: {
      title: "Read this library with the GitHub App?",
      token:
        "The access token stored for this library will be deleted. To go back, you would have to enter a token again.",
      ssh_key:
        "The deploy key stored for this library will be deleted. To go back, you would have to enter a key again.",
      unreadable: "The token or key stored for this library will be deleted.",
      kept: "The app is tried on the repository first: if it has no access, nothing changes. Versions are kept.",
      button: "Use the GitHub App",
    },
    switched: "This library is now read with the GitHub App",
    switchedDescription: "The stored token or key was deleted.",
  },
  {
    description:
      "Czym ExactDocs odczytuje repozytorium. Zapisany token ani klucz nigdy nie jest pokazywany.",
    readWith: {
      public: "Repozytorium jest publiczne: do jego odczytu nic nie jest potrzebne.",
      github_app:
        "Odczytywane przez aplikację GitHub App. Nie jest zapisany żaden token ani klucz.",
      token: "Odczytywane za pomocą tokenu dostępu, zapisanego w postaci zaszyfrowanej.",
      ssh_key: "Odczytywane za pomocą klucza wdrożeniowego, zapisanego w postaci zaszyfrowanej.",
      unreadable:
        "Token lub klucz jest zapisany, ale nie da się go już odczytać (zmienił się tajny klucz serwera).",
    },
    lost: "Aplikacja GitHub App straciła dostęp do tego repozytorium, więc nie można odczytać nowych commitów. Każda wersja nadal udostępnia to, co dotąd. Zainstaluj aplikację ponownie w tym repozytorium, a potem zsynchronizuj bibliotekę.",
    gone: "Nie można odczytać nowych commitów. Każda wersja nadal udostępnia to, co dotąd.",
    suspended:
      "Aplikacja GitHub App jest zawieszona dla tego repozytorium, więc nie można odczytać nowych commitów. Każda wersja nadal udostępnia to, co dotąd.",
    toSync: "Przejdź do synchronizacji",
    switch: "Użyj aplikacji GitHub App…",
    confirm: {
      title: "Odczytywać tę bibliotekę przez aplikację GitHub App?",
      token:
        "Token dostępu zapisany dla tej biblioteki zostanie usunięty. Aby do niego wrócić, trzeba będzie ponownie wpisać token.",
      ssh_key:
        "Klucz wdrożeniowy zapisany dla tej biblioteki zostanie usunięty. Aby do niego wrócić, trzeba będzie ponownie wpisać klucz.",
      unreadable: "Token lub klucz zapisany dla tej biblioteki zostanie usunięty.",
      kept: "Aplikacja najpierw próbuje odczytać repozytorium: jeśli nie ma dostępu, nic się nie zmieni. Wersje zostają zachowane.",
      button: "Użyj aplikacji GitHub App",
    },
    switched: "Tę bibliotekę odczytuje teraz aplikacja GitHub App",
    switchedDescription: "Zapisany token lub klucz został usunięty.",
  },
);
