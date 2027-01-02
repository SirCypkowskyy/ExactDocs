import { defineMessages, plural } from "@/shared/lib/i18n";
import { passwordMessages } from "./messages/password";
import { providersMessages } from "./messages/providers";
import { refusalMessages } from "./messages/refusals";

/** The auth slice's strings: the shell, sign-in and setup, the account panel, error screens. */
export const messages = defineMessages(
  {
    nav: {
      main: "Main",
      libraries: "Libraries",
      librariesHint: "Every imported library, its versions and its sync state.",
      search: "Search",
      searchHint: "One query across the default version of every library.",
      tools: "Tools",
      playground: "Playground",
      playgroundHint: "Compare text, vector, hybrid and agentic search side by side.",
      jobs: "Jobs",
      jobsHint: "Imports, re-syncs and embedding runs, with their progress.",
      leaderboard: "Leaderboard",
      leaderboardHint: "The most-read libraries this day, week, month or year.",
      admin: "Admin",
      overview: "Overview",
      overviewHint: "Figures, charts and what needs attention on this instance.",
      ai: "AI",
      aiHint: "Model providers, budgets and what retrieval has spent.",
      githubApp: "GitHub App",
      githubAppHint: "The app that reads private GitHub repositories.",
      users: "Users",
      usersHint: "Accounts, roles and how people sign in.",
      accessLog: "Access log",
      accessLogHint: "Which token read which library, and when.",
      menu: "Menu",
      sheetDescription: "Pages and your account",
      skipToContent: "Skip to content",
      home: "ExactDocs, libraries",
      searchAll: "Search all libraries",
    },
    account: {
      menuLabel: (name: string) => `Account: ${name}`,
      accountAndTokens: "Account and API tokens",
      title: "Account",
      description:
        "Who you are signed in as, and the tokens that let an agent read documentation for you.",
      signedInAs: "Signed in as",
      username: "Username",
      role: "Role",
      signedIn: "Signed in",
      throughAccess: "through Cloudflare Access",
    },
    roles: { admin: "Admin", user: "User" } as Record<string, string>,
    signOut: {
      action: "Sign out",
      failed: "Couldn't sign out. Try again.",
      accessHint: "Signs you out of Cloudflare Access",
    },
    layout: {
      tagline: "Documentation, word for word: every answer names its library, version and commit.",
    },
    signIn: {
      title: "Sign in",
      intro: "Sign in to this ExactDocs server.",
      username: "Username",
      password: "Password",
      submit: "Sign in",
      or: "or",
      withProvider: (name: string) => `Sign in with ${name}`,
    },
    setup: {
      title: "Create the admin account",
      intro: "First run. This account becomes the admin of this server.",
      username: "Username",
      password: "Password",
      passwordHint: (min: number) =>
        `At least ${min} characters. A short phrase of unrelated words works well.`,
      confirm: "Repeat the password",
      submit: "Create account and sign in",
    },
    ...refusalMessages.en,
    screens: {
      notFound: "Page not found",
      nothingHere: "There is nothing at this address.",
      backToLibraries: "Back to libraries",
      cantLoad: "This page couldn't be loaded",
      cantReach: "Can't reach the server",
      tryAgain: "Try again",
      loading: "Loading ",
    },
    preferences: {
      browser: "Kept in this browser. Sign in to keep them with your account.",
      saving: "Saving to your account…",
      saved: "Saved to your account, so they follow you to any browser.",
      unavailable: "Kept in this browser: this server does not store interface preferences yet.",
      error: "Couldn't reach your account's settings. Your choices still apply in this browser.",
    },
    ...passwordMessages.en,
    ...providersMessages.en,
    leaderboard: {
      label: "Show me on the leaderboard",
      description:
        "Lets people on this server see your username with how many documents you read, searched and asked about. Only counts are shown, never what you read or searched for.",
      on: "The people leaderboard is on.",
      off: "The people leaderboard is off on this server, so nobody is shown by name. Your choice is kept for when an operator turns it on.",
      unavailable: "Your account's choice couldn't be loaded, so it can't be changed right now.",
      notSaved: "Couldn't save this choice, so it is back to what your account says.",
    },
  },
  {
    nav: {
      main: "Główna",
      libraries: "Biblioteki",
      librariesHint: "Wszystkie zaimportowane biblioteki, ich wersje i stan synchronizacji.",
      search: "Wyszukiwanie",
      searchHint: "Jedno zapytanie w domyślnej wersji każdej biblioteki.",
      tools: "Narzędzia",
      playground: "Piaskownica",
      playgroundHint:
        "Porównaj obok siebie wyszukiwanie tekstowe, wektorowe, hybrydowe i agentowe.",
      jobs: "Zadania",
      jobsHint: "Importy, ponowne synchronizacje i przebiegi embeddingu wraz z postępem.",
      leaderboard: "Ranking",
      leaderboardHint: "Najczęściej czytane biblioteki dnia, tygodnia, miesiąca lub roku.",
      admin: "Administracja",
      overview: "Przegląd",
      overviewHint: "Liczby, wykresy i to, co na tej instancji wymaga uwagi.",
      ai: "AI",
      aiHint: "Dostawcy modeli, budżety i to, ile wydało wyszukiwanie.",
      githubApp: "GitHub App",
      githubAppHint: "Aplikacja, która czyta prywatne repozytoria z GitHuba.",
      users: "Użytkownicy",
      usersHint: "Konta, role i sposoby logowania.",
      accessLog: "Dziennik dostępu",
      accessLogHint: "Który token czytał którą bibliotekę i kiedy.",
      menu: "Menu",
      sheetDescription: "Strony i Twoje konto",
      skipToContent: "Przejdź do treści",
      home: "ExactDocs, biblioteki",
      searchAll: "Szukaj we wszystkich bibliotekach",
    },
    account: {
      menuLabel: (name) => `Konto: ${name}`,
      accountAndTokens: "Konto i tokeny API",
      title: "Konto",
      description:
        "Konto, na którym pracujesz, i tokeny, dzięki którym agent czyta dla Ciebie dokumentację.",
      signedInAs: "Zalogowano jako",
      username: "Nazwa użytkownika",
      role: "Rola",
      signedIn: "Logowanie",
      throughAccess: "przez Cloudflare Access",
    },
    roles: { admin: "Administrator", user: "Użytkownik" },
    signOut: {
      action: "Wyloguj się",
      failed: "Nie udało się wylogować. Spróbuj ponownie.",
      accessHint: "Wylogowuje z Cloudflare Access",
    },
    layout: {
      tagline:
        "Dokumentacja słowo w słowo: każda odpowiedź podaje swoją bibliotekę, wersję i commit.",
    },
    signIn: {
      title: "Zaloguj się",
      intro: "Zaloguj się do tego serwera ExactDocs.",
      username: "Nazwa użytkownika",
      password: "Hasło",
      submit: "Zaloguj się",
      or: "lub",
      withProvider: (name) => `Zaloguj się przez ${name}`,
    },
    setup: {
      title: "Utwórz konto administratora",
      intro: "Pierwsze uruchomienie. To konto zostanie administratorem tego serwera.",
      username: "Nazwa użytkownika",
      password: "Hasło",
      passwordHint: (min) =>
        `Co najmniej ${plural.pl(min, { one: "# znak", few: "# znaki", many: "# znaków" })}. Dobrze sprawdza się krótka fraza z niepowiązanych słów.`,
      confirm: "Powtórz hasło",
      submit: "Utwórz konto i zaloguj się",
    },
    ...refusalMessages.pl,
    screens: {
      notFound: "Nie znaleziono strony",
      nothingHere: "Pod tym adresem nic nie ma.",
      backToLibraries: "Wróć do bibliotek",
      cantLoad: "Nie udało się wczytać strony",
      cantReach: "Brak połączenia z serwerem",
      tryAgain: "Spróbuj ponownie",
      loading: "Wczytywanie ",
    },
    preferences: {
      browser: "Zapisane w tej przeglądarce. Zaloguj się, aby zachować je na swoim koncie.",
      saving: "Zapisywanie na Twoim koncie…",
      saved: "Zapisane na Twoim koncie, więc działają w każdej przeglądarce.",
      unavailable:
        "Zapisane w tej przeglądarce: ten serwer nie przechowuje jeszcze ustawień interfejsu.",
      error:
        "Nie udało się połączyć z ustawieniami Twojego konta. Twoje wybory nadal działają w tej przeglądarce.",
    },
    ...passwordMessages.pl,
    ...providersMessages.pl,
    leaderboard: {
      label: "Pokazuj mnie w rankingu",
      description:
        "Pozwala osobom na tym serwerze zobaczyć Twoją nazwę użytkownika i liczbę przeczytanych dokumentów, wyszukiwań i pytań. Widać tylko liczby, nigdy to, co czytasz lub czego szukasz.",
      on: "Ranking osób jest włączony.",
      off: "Ranking osób jest wyłączony na tym serwerze, więc nikt nie jest pokazywany z nazwy. Twój wybór zostanie zachowany na czas, gdy operator go włączy.",
      unavailable:
        "Nie udało się wczytać wyboru zapisanego na Twoim koncie, więc nie można go teraz zmienić.",
      notSaved: "Nie udało się zapisać tej zmiany, więc przywrócono wybór z Twojego konta.",
    },
  },
);

/** A role's name in the UI language; an unknown role shows as the server sent it. */
export function roleName(roles: Record<string, string>, role: string | undefined): string {
  if (!role) return "";
  return roles[role] ?? role;
}
