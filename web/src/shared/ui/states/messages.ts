import { defineMessages } from "@/shared/lib/i18n";

/** Words of the shared loading, empty and error states. */
export const stateMessages = defineMessages(
  {
    failure: {
      noAnswer: "ExactDocs didn't answer. Check that it is running, then try again.",
      server: (status: number) =>
        `The server failed to answer (error ${status}). The problem is on the server's side. Try again in a moment.`,
      interface: "ExactDocs ran into an error of its own. Try again, or reload the page.",
    },
    copyFailed: "Couldn't copy. Your browser blocked access to the clipboard.",
    searchedFor: (q: string) => `Search: “${q}”.`,
    filteredBy: (filters: string) => `Filters: ${filters}.`,
    optionsFailed: "Couldn't load the options.",
    tagsFailed: "Couldn't load the tags.",
    refreshFailed: "Couldn't refresh this, so it may be out of date.",
    requestId: "Request ID:",
    requestIdWhat: "request ID",
  },
  {
    failure: {
      noAnswer: "ExactDocs nie odpowiada. Sprawdź, czy działa, i spróbuj ponownie.",
      server: (status) =>
        `Serwer nie obsłużył żądania (błąd ${status}). Problem leży po stronie serwera. Spróbuj ponownie za chwilę.`,
      interface: "Wystąpił błąd w ExactDocs. Spróbuj ponownie albo odśwież stronę.",
    },
    copyFailed: "Nie udało się skopiować. Przeglądarka zablokowała dostęp do schowka.",
    searchedFor: (q) => `Szukano: „${q}”.`,
    filteredBy: (filters) => `Filtry: ${filters}.`,
    optionsFailed: "Nie udało się wczytać opcji.",
    tagsFailed: "Nie udało się wczytać tagów.",
    refreshFailed: "Nie udało się tego odświeżyć, więc może być nieaktualne.",
    requestId: "ID żądania:",
    requestIdWhat: "ID żądania",
  },
);
