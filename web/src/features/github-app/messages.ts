import { defineMessages, plural } from "@/shared/lib/i18n";

/** Strings of the GitHub App page. The app's name and addresses stay as GitHub gave them. */
export const messages = defineMessages(
  {
    page: {
      title: "GitHub App",
      description:
        "ExactDocs reads private GitHub repositories with an app of yours, one for each account or organization. An app only reads the repositories you install it on, and nobody pastes a token.",
      loading: "Loading the GitHub Apps",
      loadFailed: "The GitHub Apps could not be loaded.",
      finishing: "Connecting the app GitHub created…",
    },
    app: {
      title: "Connected apps",
      clientId: "Client ID",
      usedBy: (n: number) => plural.en(n, { one: "# library", other: "# libraries" }),
      newTab: "(opens in a new tab)",
      configured:
        "This app is set in the server's configuration, so it can't be changed here. Whoever runs the server changes it.",
      another: "Connect another app",
      anotherHint:
        "An app reads the repositories of the account that owns it, so another organization needs an app of its own. ExactDocs picks the right one.",
      close: "Close",
      remove: "Remove",
      connected: "GitHub App connected",
      connectedHint: "Install it on the repositories it should read, then add them as libraries.",
    },
    groups: {
      personal: "Personal account",
      organizations: "Organizations",
      other: "Other apps",
    },
    unreadable: {
      title: (app: string) => `The app ${app} can't be read`,
      body: "The server's secret key has changed since the app was connected, so its private key no longer opens. Connect the app again with a new key, or remove it.",
    },
    remove: {
      title: (app: string) => `Remove ${app}?`,
      body: "ExactDocs forgets the app and its private key.",
      stays: "The app stays on GitHub, where you can delete it in its settings.",
      next: "It stays on GitHub: next you can delete it there too.",
      losing: (n: number) =>
        plural.en(n, {
          one: "# library is read with it. It stops syncing until it gets another way in: another app or an access token. Its imported versions stay available.",
          other:
            "# libraries are read with it. They stop syncing until they get another way in: another app or an access token. Their imported versions stay available.",
        }),
      none: "No library is read with it.",
      button: "Remove app",
      removed: "GitHub App removed",
    },
    leftover: {
      title: (app: string) => `Delete ${app} on GitHub too?`,
      person: (owner: string) =>
        `It is removed from ExactDocs, but the app still exists on GitHub. To delete it, be signed in there as ${owner}.`,
      organization: (owner: string) =>
        `It is removed from ExactDocs, but the app still exists on GitHub. An owner of ${owner} can delete it there.`,
      button: "Delete on GitHub",
    },
    create: {
      title: "Create an app on GitHub",
      description:
        "The app may read repository contents, nothing else. Confirm it on GitHub and you come back here with the app connected.",
      account: "Account or organization (optional)",
      accountHint:
        "Whose repositories the app is for: it belongs to them and is named after them. Leave it empty for the account you are signed in to on GitHub.",
      ownerOrganization: (owner: string) =>
        `The repository belongs to ${owner}, so the app has to as well. One of its owners creates it.`,
      ownerPerson: (owner: string) =>
        `The repository belongs to ${owner}'s own account, so the app has to as well. Be signed in to GitHub as ${owner}.`,
      ownerUnknown: (owner: string) =>
        `The app has to belong to ${owner}, like the repository. Leave this empty if that is your own GitHub account.`,
      nameHint: (account: string) =>
        account
          ? `GitHub asks for the app's name and suggests “ExactDocs ${account}”, with a random ending if that is taken. You can change it there.`
          : "GitHub asks for the app's name and suggests one like “ExactDocs 1a2b3c”. The ending is random because names are unique across all of GitHub. You can change it there.",
      submit: "Continue on GitHub",
    },
    inline: {
      create:
        "The app may read repository contents, nothing else. Confirm it on GitHub and you come back here.",
      existing: "It needs the repository permission Contents: read-only.",
      toExisting: "I already have an app",
      toCreate: "Create a new app instead",
    },
    existing: {
      title: "Use an app you already have",
      description:
        "For example one on GitHub Enterprise. It needs the repository permission Contents: read-only.",
      clientId: "Client ID",
      clientIdHint: "On the app's settings page on GitHub.",
      key: "Private key",
      keyHint:
        "Generate it on the app's settings page, then choose the .pem file. It is tried on GitHub, stored encrypted and never shown again.",
      submit: "Connect app",
    },
    address: "GitHub address",
    addressHint: "Change it only if your GitHub is not github.com.",
    errors: {
      noClientId: "Enter the app's client ID.",
      noKey: "Paste the app's private key, or choose its file.",
      notKey: "That isn't a private key. Use the .pem file GitHub generated for the app.",
      address: "Enter only the address of GitHub (https://github.com/), without a repository.",
      account: "Enter the account's name as in its address on GitHub.",
      invalid:
        "No GitHub App answers to these details. Check the GitHub address and that the key is the .pem file GitHub generated.",
      refused:
        "GitHub does not accept this key for this client ID. Check both; if they are right, check the server's clock.",
      readOnly: "The app is set in the server's configuration now, so it can't be changed here.",
      setupFailed:
        "Nothing was connected: this page did not ask for that answer from GitHub, it was used already, or it took longer than an hour. Start again. If GitHub created an app, delete it there first.",
      sessionEnded: "Your session ended. Sign in and start again.",
      adminsOnly: "Only admins can connect a GitHub App.",
    },
  },
  {
    page: {
      title: "GitHub App",
      description:
        "ExactDocs czyta prywatne repozytoria z GitHuba za pomocą Twojej aplikacji, osobnej dla każdego konta lub organizacji. Aplikacja czyta tylko te repozytoria, w których ją zainstalujesz, i nikt nie wkleja tokenów.",
      loading: "Wczytywanie aplikacji",
      loadFailed: "Nie udało się wczytać aplikacji.",
      finishing: "Podłączanie aplikacji utworzonej na GitHubie…",
    },
    app: {
      title: "Podłączone aplikacje",
      clientId: "Client ID",
      usedBy: (n) =>
        plural.pl(n, { one: "# biblioteka", few: "# biblioteki", many: "# bibliotek" }),
      newTab: "(otwiera się w nowej karcie)",
      configured:
        "Ta aplikacja jest ustawiona w konfiguracji serwera, więc nie można jej tutaj zmienić. Robi to osoba, która zarządza serwerem.",
      another: "Podłącz kolejną aplikację",
      anotherHint:
        "Aplikacja czyta repozytoria konta, do którego należy, więc inna organizacja potrzebuje osobnej aplikacji. ExactDocs sam wybiera właściwą.",
      close: "Zamknij",
      remove: "Usuń",
      connected: "Podłączono aplikację GitHub App",
      connectedHint:
        "Zainstaluj ją w repozytoriach, które ma czytać, a potem dodaj je jako biblioteki.",
    },
    groups: {
      personal: "Konto osobiste",
      organizations: "Organizacje",
      other: "Inne aplikacje",
    },
    unreadable: {
      title: (app) => `Nie można odczytać aplikacji ${app}`,
      body: "Klucz tajny serwera zmienił się od czasu podłączenia aplikacji, więc nie da się już odczytać jej klucza prywatnego. Podłącz aplikację ponownie z nowym kluczem albo ją usuń.",
    },
    remove: {
      title: (app) => `Usunąć aplikację ${app}?`,
      body: "ExactDocs zapomni aplikację i jej klucz prywatny.",
      stays: "Sama aplikacja pozostanie na GitHubie, gdzie możesz ją skasować w jej ustawieniach.",
      next: "Na GitHubie aplikacja zostanie: w następnym kroku możesz skasować ją także tam.",
      losing: (n) =>
        plural.pl(n, {
          one: "Czyta ona # bibliotekę. Przestanie się ona synchronizować, dopóki nie dostanie innego dostępu: innej aplikacji lub tokenu. Zaimportowane wersje pozostaną dostępne.",
          few: "Czyta ona # biblioteki. Przestaną się one synchronizować, dopóki nie dostaną innego dostępu: innej aplikacji lub tokenu. Zaimportowane wersje pozostaną dostępne.",
          many: "Czyta ona # bibliotek. Przestaną się one synchronizować, dopóki nie dostaną innego dostępu: innej aplikacji lub tokenu. Zaimportowane wersje pozostaną dostępne.",
        }),
      none: "Nie czyta ona żadnej biblioteki.",
      button: "Usuń aplikację",
      removed: "Usunięto aplikację GitHub App",
    },
    leftover: {
      title: (app) => `Skasować ${app} także na GitHubie?`,
      person: (owner) =>
        `Aplikacja jest usunięta z ExactDocs, ale nadal istnieje na GitHubie. Aby ją skasować, zaloguj się tam jako ${owner}.`,
      organization: (owner) =>
        `Aplikacja jest usunięta z ExactDocs, ale nadal istnieje na GitHubie. Może ją tam skasować właściciel organizacji ${owner}.`,
      button: "Skasuj na GitHubie",
    },
    create: {
      title: "Utwórz aplikację na GitHubie",
      description:
        "Aplikacja może czytać zawartość repozytoriów i nic więcej. Potwierdź ją na GitHubie, a wrócisz tutaj z podłączoną aplikacją.",
      account: "Konto lub organizacja (opcjonalnie)",
      accountHint:
        "Czyje repozytoria ma czytać aplikacja: będzie do nich należeć i dostanie ich nazwę. Zostaw puste, aby użyć konta, na którym jesteś zalogowany na GitHubie.",
      ownerOrganization: (owner) =>
        `Repozytorium należy do ${owner}, więc aplikacja też musi. Tworzy ją jeden z właścicieli tej organizacji.`,
      ownerPerson: (owner) =>
        `Repozytorium należy do prywatnego konta ${owner}, więc aplikacja też musi. Zaloguj się na GitHubie jako ${owner}.`,
      ownerUnknown: (owner) =>
        `Aplikacja musi należeć do ${owner}, tak jak repozytorium. Zostaw puste, jeśli to Twoje własne konto GitHub.`,
      nameHint: (account) =>
        account
          ? `GitHub zapyta o nazwę aplikacji i podpowie „ExactDocs ${account}”, a jeśli jest zajęta, z losową końcówką. Możesz ją tam zmienić.`
          : "GitHub zapyta o nazwę aplikacji i podpowie na przykład „ExactDocs 1a2b3c”. Końcówka jest losowa, bo nazwy są unikalne na całym GitHubie. Możesz ją tam zmienić.",
      submit: "Przejdź do GitHuba",
    },
    inline: {
      create:
        "Aplikacja może czytać zawartość repozytoriów i nic więcej. Potwierdź ją na GitHubie, a wrócisz tutaj.",
      existing: "Aplikacja potrzebuje uprawnienia Contents: read-only do repozytoriów.",
      toExisting: "Mam już aplikację",
      toCreate: "Utwórz nową aplikację",
    },
    existing: {
      title: "Użyj aplikacji, którą już masz",
      description:
        "Na przykład z GitHub Enterprise. Potrzebuje uprawnienia Contents: read-only do repozytoriów.",
      clientId: "Client ID",
      clientIdHint: "Na stronie ustawień aplikacji na GitHubie.",
      key: "Klucz prywatny",
      keyHint:
        "Wygeneruj go na stronie ustawień aplikacji i wybierz plik .pem. Zostanie sprawdzony na GitHubie, zapisany w postaci zaszyfrowanej i nigdy więcej nie będzie pokazany.",
      submit: "Podłącz aplikację",
    },
    address: "Adres GitHuba",
    addressHint: "Zmień go tylko wtedy, gdy Twój GitHub to nie github.com.",
    errors: {
      noClientId: "Podaj Client ID aplikacji.",
      noKey: "Wklej klucz prywatny aplikacji albo wybierz jego plik.",
      notKey:
        "To nie jest klucz prywatny. Użyj pliku .pem wygenerowanego dla aplikacji na GitHubie.",
      address: "Podaj sam adres GitHuba (https://github.com/), bez repozytorium.",
      account: "Podaj nazwę konta taką jak w jego adresie na GitHubie.",
      invalid:
        "Pod tymi danymi nie odpowiada żadna aplikacja GitHub App. Sprawdź adres GitHuba i to, czy klucz to plik .pem wygenerowany na GitHubie.",
      refused:
        "GitHub nie przyjmuje tego klucza dla tego Client ID. Sprawdź jedno i drugie, a jeśli są poprawne, sprawdź zegar serwera.",
      readOnly:
        "Aplikacja jest teraz ustawiona w konfiguracji serwera, więc nie można jej tutaj zmienić.",
      setupFailed:
        "Nic nie podłączono: ta strona nie prosiła o tę odpowiedź z GitHuba, została ona już użyta albo minęła ponad godzina. Zacznij od nowa. Jeśli GitHub utworzył aplikację, najpierw ją tam usuń.",
      sessionEnded: "Twoja sesja wygasła. Zaloguj się i zacznij od nowa.",
      adminsOnly: "Tylko administratorzy mogą podłączyć aplikację GitHub App.",
    },
  },
);
