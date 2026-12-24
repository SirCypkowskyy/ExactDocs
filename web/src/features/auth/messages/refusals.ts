import { defineMessages, plural } from "@/shared/lib/i18n";

/** Why a sign-in, a setup or a form of them is refused, by the page or by the server. */
export const refusalMessages = defineMessages(
  {
    validation: {
      enterUsername: "Enter your username.",
      enterPassword: "Enter your password.",
      chooseUsername: "Choose a username.",
      atMost: (n: number) => `Use at most ${n} characters.`,
      atLeast: (n: number) => `Use at least ${n} characters.`,
      noSpaces: "No spaces, please.",
      mismatch: "The passwords don't match.",
    },
    refusal: {
      appNotApproved: (org: string) =>
        `The organization ${org} has not approved this app. Ask an organization owner to approve the ExactDocs OAuth App in GitHub settings.`,
      ssoRequired: (org: string) =>
        `Please authorize SSO for ${org}. Authorize the ExactDocs OAuth App for your organization in GitHub settings, then try again.`,
      orgDenied: (org: string) =>
        `The organization ${org} refused access. Ask an organization owner to check the ExactDocs OAuth App permissions.`,
      teamRequired:
        "You are not a member of an allowed team. Ask an organization owner to add you to a team allowed to use this server.",
      orgRequired:
        "You are not a member of an allowed organization. Ask an organization owner to check your membership.",
      revoked: "Your identity provider revoked this sign-in. Sign in again to authorize access.",
      notAllowed:
        "Your identity provider signed you in, but you are not in a group allowed to use this server. Ask an admin to add you.",
      disabled: "Your account is disabled. Ask an admin to enable it.",
      usernameTaken:
        "No account could be created for you: your username is taken. Ask an admin for help.",
      providerDown:
        "Your identity provider can't be reached right now. Try again in a moment, or sign in with a password.",
      cancelled: "Your identity provider did not sign you in. Try again.",
      failed: "The sign-in could not be completed. Start it again from this page.",
      notLinked:
        "That identity is not linked to an account on this server. Sign in another way, then link it under Account, Sign-in.",
    },
    errors: {
      adminCreated: "The admin account was created, but signing in failed.",
      signIn: "Sign in",
      invalidCredentials: "That username and password don't match.",
      waitLittle: "Wait a little, then try again.",
      tryAgainIn: (seconds: number) =>
        `Try again in ${seconds} ${seconds === 1 ? "second" : "seconds"}.`,
      tooMany: (when: string) => `Too many failed sign-ins. ${when}`,
      alreadySetUp: "This server already has an admin.",
      signInInstead: "Sign in instead",
      setupRequired: "This server has no admin yet.",
      setItUp: "Set it up",
    },
  },
  {
    validation: {
      enterUsername: "Wpisz nazwę użytkownika.",
      enterPassword: "Wpisz hasło.",
      chooseUsername: "Wybierz nazwę użytkownika.",
      atMost: (n) =>
        `Użyj najwyżej ${plural.pl(n, { one: "# znaku", few: "# znaków", many: "# znaków" })}.`,
      atLeast: (n) =>
        `Użyj co najmniej ${plural.pl(n, { one: "# znaku", few: "# znaków", many: "# znaków" })}.`,
      noSpaces: "Bez spacji, proszę.",
      mismatch: "Hasła się nie zgadzają.",
    },
    refusal: {
      appNotApproved: (org) =>
        `Organizacja ${org} nie zatwierdziła tej aplikacji. Poproś właściciela organizacji o zatwierdzenie aplikacji OAuth ExactDocs w ustawieniach GitHuba.`,
      ssoRequired: (org) =>
        `Autoryzuj SSO dla ${org}. Zatwierdź aplikację OAuth ExactDocs dla swojej organizacji w ustawieniach GitHuba, a potem spróbuj ponownie.`,
      orgDenied: (org) =>
        `Organizacja ${org} odmówiła dostępu. Poproś właściciela organizacji o sprawdzenie uprawnień aplikacji OAuth ExactDocs.`,
      teamRequired:
        "Nie należysz do żadnego dozwolonego zespołu. Poproś właściciela organizacji o dodanie Cię do zespołu z dostępem do tego serwera.",
      orgRequired:
        "Nie należysz do żadnej dozwolonej organizacji. Poproś właściciela organizacji o sprawdzenie Twojego członkostwa.",
      revoked:
        "Dostawca tożsamości cofnął to logowanie. Zaloguj się ponownie, aby przyznać dostęp.",
      notAllowed:
        "Dostawca tożsamości Cię zalogował, ale nie należysz do grupy z dostępem do tego serwera. Poproś administratora o dodanie Cię.",
      disabled: "Twoje konto jest wyłączone. Poproś administratora o jego włączenie.",
      usernameTaken:
        "Nie udało się utworzyć dla Ciebie konta: Twoja nazwa użytkownika jest zajęta. Poproś administratora o pomoc.",
      providerDown:
        "Dostawca tożsamości jest teraz nieosiągalny. Spróbuj ponownie za chwilę albo zaloguj się hasłem.",
      cancelled: "Dostawca tożsamości Cię nie zalogował. Spróbuj ponownie.",
      failed: "Nie udało się dokończyć logowania. Zacznij je od nowa na tej stronie.",
      notLinked:
        "Ta tożsamość nie jest powiązana z żadnym kontem na tym serwerze. Zaloguj się w inny sposób, a potem powiąż ją w zakładce Konto, Logowanie.",
    },
    errors: {
      adminCreated: "Konto administratora zostało utworzone, ale logowanie się nie powiodło.",
      signIn: "Zaloguj się",
      invalidCredentials: "Nazwa użytkownika i hasło nie pasują do siebie.",
      waitLittle: "Odczekaj chwilę i spróbuj ponownie.",
      tryAgainIn: (seconds) =>
        `Spróbuj ponownie za ${plural.pl(seconds, { one: "# sekundę", few: "# sekundy", many: "# sekund" })}.`,
      tooMany: (when) => `Zbyt wiele nieudanych logowań. ${when}`,
      alreadySetUp: "Ten serwer ma już administratora.",
      signInInstead: "Zaloguj się",
      setupRequired: "Ten serwer nie ma jeszcze administratora.",
      setItUp: "Skonfiguruj go",
    },
  },
);
