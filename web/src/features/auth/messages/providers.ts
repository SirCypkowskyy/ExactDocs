import { defineMessages } from "@/shared/lib/i18n";

/** The strings of the account's linked sign-in providers. */
export const providersMessages = defineMessages(
  {
    providers: {
      title: "Linked sign-in providers",
      description:
        "Link another way to sign in to this same account. Nothing else changes: your role and groups stay as they are.",
      loading: "Loading sign-in providers",
      loadFailed: "Couldn't load your sign-in providers.",
      list: "Sign-in providers",
      linked: "Linked",
      linkedSince: (date: string) => `Linked · since ${date}`,
      origin: "Created your account",
      notLinked: "Not linked",
      notConfigured: "No longer offered by this server",
      link: (name: string) => `Link ${name}`,
      unlink: "Unlink",
      unlinkName: (name: string) => `Unlink ${name}`,
      cannotUnlink: (name: string) =>
        `This is your only way to sign in: the account was created with ${name} and has no password, so it can't be unlinked.`,
      confirmTitle: (name: string) => `Unlink ${name}?`,
      confirmBody: (name: string) =>
        `You will no longer be able to sign in with ${name}. The sessions you have now stay signed in, and you can link it again later.`,
      confirm: "Unlink",
      unlinkedToast: (name: string) => `${name} unlinked`,
      linkedToast: (name: string) => `${name} linked`,
      linkedToastHint: (name: string) => `You can now sign in with ${name}.`,
      linkedGeneric: "Sign-in provider linked",
      linkErrors: {
        elsewhere:
          "That identity is already linked to another ExactDocs account. Unlink it there first, or sign in with it to use that account.",
        alreadyLinked:
          "This account already has an identity of that provider. Unlink it first to link a different one.",
        notAllowed:
          "The provider signed you in, but that identity is not in a group allowed to use this server, so it was not linked.",
        notLinked: "That identity could not be linked to this account. Start again from this page.",
        cancelled: "The provider did not confirm the link, so nothing changed. Try again.",
        sessionEnded: "Your session ended before the link finished, so nothing changed.",
        signIn: "Sign in again",
        unavailable: "The provider can't be reached right now. Try again in a moment.",
        failed:
          "The link could not be completed, so nothing changed. Start it again from this page.",
      },
      errors: {
        alreadyLinked: (name: string) => `${name} is already linked to this account.`,
        unknown: (name: string) => `${name} is no longer offered by this server.`,
        unavailable: (name: string) => `${name} can't be reached right now. Try again in a moment.`,
        notLinked: (name: string) => `${name} was not linked any more.`,
        lastMethod: (name: string) =>
          `${name} is your only way to sign in, so it can't be unlinked.`,
        sessionEnded: "Your session has ended.",
        signIn: "Sign in again",
      },
    },
  },
  {
    providers: {
      title: "Powiązani dostawcy logowania",
      description:
        "Powiąż inny sposób logowania z tym samym kontem. Nic poza tym się nie zmienia: Twoja rola i grupy zostają takie same.",
      loading: "Wczytywanie dostawców logowania",
      loadFailed: "Nie udało się wczytać dostawców logowania.",
      list: "Dostawcy logowania",
      linked: "Powiązano",
      linkedSince: (date) => `Powiązano · od ${date}`,
      origin: "Utworzono nim konto",
      notLinked: "Niepowiązany",
      notConfigured: "Ten serwer już go nie oferuje",
      link: (name) => `Powiąż konto ${name}`,
      unlink: "Odłącz",
      unlinkName: (name) => `Odłącz ${name}`,
      cannotUnlink: (name) =>
        `To Twój jedyny sposób logowania: konto utworzono przez ${name} i nie ma ono hasła, więc nie można go odłączyć.`,
      confirmTitle: (name) => `Odłączyć ${name}?`,
      confirmBody: (name) =>
        `Nie będzie już można logować się przez ${name}. Obecne sesje pozostaną zalogowane, a dostawcę można później powiązać ponownie.`,
      confirm: "Odłącz",
      unlinkedToast: (name) => `Odłączono konto ${name}`,
      linkedToast: (name) => `Powiązano konto ${name}`,
      linkedToastHint: (name) => `Możesz teraz logować się przez ${name}.`,
      linkedGeneric: "Powiązano dostawcę logowania",
      linkErrors: {
        elsewhere:
          "Ta tożsamość jest już powiązana z innym kontem ExactDocs. Najpierw ją tam odłącz albo zaloguj się nią, aby użyć tamtego konta.",
        alreadyLinked:
          "To konto ma już tożsamość tego dostawcy. Najpierw ją odłącz, aby powiązać inną.",
        notAllowed:
          "Dostawca Cię zalogował, ale ta tożsamość nie należy do grupy z dostępem do tego serwera, więc nie została powiązana.",
        notLinked:
          "Nie udało się powiązać tej tożsamości z tym kontem. Zacznij od nowa na tej stronie.",
        cancelled:
          "Dostawca nie potwierdził powiązania, więc nic się nie zmieniło. Spróbuj ponownie.",
        sessionEnded: "Twoja sesja zakończyła się przed powiązaniem, więc nic się nie zmieniło.",
        signIn: "Zaloguj się ponownie",
        unavailable: "Dostawca jest teraz nieosiągalny. Spróbuj ponownie za chwilę.",
        failed:
          "Nie udało się dokończyć powiązania, więc nic się nie zmieniło. Zacznij je od nowa na tej stronie.",
      },
      errors: {
        alreadyLinked: (name) => `Dostawca ${name} jest już powiązany z tym kontem.`,
        unknown: (name) => `Ten serwer nie oferuje już logowania przez ${name}.`,
        unavailable: (name) =>
          `Dostawca ${name} jest teraz nieosiągalny. Spróbuj ponownie za chwilę.`,
        notLinked: (name) => `Dostawca ${name} nie był już powiązany.`,
        lastMethod: (name) =>
          `Logowanie przez ${name} to Twój jedyny sposób logowania, więc nie można go odłączyć.`,
        sessionEnded: "Twoja sesja się zakończyła.",
        signIn: "Zaloguj się ponownie",
      },
    },
  },
);
