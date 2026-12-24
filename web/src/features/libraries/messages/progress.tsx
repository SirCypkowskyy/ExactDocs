import type { ReactNode } from "react";
import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";
import { jobKindMessages } from "./job-kinds";

/** Strings of a running job: the import screen, a job's line, cancelling it, the files it skipped. */

export const progressMessages = defineMessages(
  {
    ...jobKindMessages.en,
    waitingForWorker: "Waiting for a free worker",
    valueText: (done: number, total: number) =>
      `${formatNumber(done, "en")} of ${formatNumber(total, "en")}`,
    heading: {
      failed: "Import failed",
      cancelled: "Import cancelled",
      imported: "Imported",
      importing: "Importing",
    },
    commit: " commit",
    gone: "We can't find this import any more, so its progress can't be shown. The library list shows where things stand.",
    lostContact: "Lost contact, retrying…",
    lineGone: (label: string) => `Progress for ${label} is gone.`,
    stopped: "Its progress can't be shown.",
    cancelLabel: (id: string) => `the import of ${id}`,
    libraryFailed: (settings: (text: string) => ReactNode) => (
      <>
        The library was created, but this version did not finish importing, so it has no articles
        yet. Fix the cause below, then sync it again from the library's {settings("settings page")}.
      </>
    ),
    versionFailed:
      "This version did not finish importing, so it was not added. Fix the cause below, then add it again.",
    serverDetails: "Details from the server",
    noReason: "No reason was recorded.",
    addAnother: "Add another",
    backToLibraries: "Back to libraries",
    canLeave:
      "You can leave this page. The import keeps running, and the library list shows how it went.",
    toast: {
      imported: (what: string) => `Imported ${what}`,
      importedDetail: (done: number, skipped: string) =>
        `${plural.en(done, { one: "# file", other: "# files" })} imported${skipped !== "0" ? `, ${skipped} skipped` : ""}.`,
      failed: (what: string) => `Import of ${what} failed`,
    },
    cancel: {
      cancelling: "Cancelling after the current step…",
      ask: (label: string) => `Cancel ${label}?`,
      willNotStart: "It has not started, so it never will.",
      stopsAfterStep: "It stops after the current step and keeps what it finished.",
      confirm: "Yes, cancel",
      keep: "Keep it",
      failed: "Couldn't cancel the job.",
      forbidden: "Your role on this library doesn't allow cancelling jobs.",
      ended: "The job ended before it could be cancelled.",
    },
    skipped: {
      title: "Skipped files",
      leftOut: "These were left out of the version. The rest was imported.",
      firstOnly: (n: number) =>
        `Showing the first ${plural.en(n, { one: "skipped file", other: "# skipped files" })}. More were skipped for the same kinds of reasons.`,
      notes: "Imported with a note",
      columns: { path: "Path", problem: "Problem", result: "Result" },
      results: { skipped: "Skipped" },
      find: "Find a file",
      findPlaceholder: "Path or reason",
      noMatch: "No file matches",
      copyPath: "Copy path",
      pathCopied: "Copied the path.",
    },
  },
  {
    ...jobKindMessages.pl,
    waitingForWorker: "Czeka na wolny proces roboczy",
    valueText: (done, total) => `${formatNumber(done, "pl")} z ${formatNumber(total, "pl")}`,
    heading: {
      failed: "Nieudany import",
      cancelled: "Anulowany import",
      imported: "Zaimportowano",
      importing: "Importowanie",
    },
    commit: " commit",
    gone: "Nie można już znaleźć tego importu, więc nie da się pokazać jego postępu. Aktualny stan widać na liście bibliotek.",
    lostContact: "Utracono połączenie, ponawianie…",
    lineGone: (label) => `Postęp dla ${label} nie jest już dostępny.`,
    stopped: "Nie można pokazać postępu.",
    cancelLabel: (id) => `import ${id}`,
    libraryFailed: (settings) => (
      <>
        Biblioteka została utworzona, ale import tej wersji się nie zakończył, więc nie ma ona
        jeszcze artykułów. Usuń przyczynę opisaną poniżej, a potem ponownie zsynchronizuj bibliotekę
        na {settings("stronie ustawień")}.
      </>
    ),
    versionFailed:
      "Import tej wersji się nie zakończył, więc nie została dodana. Usuń przyczynę opisaną poniżej i dodaj ją ponownie.",
    serverDetails: "Szczegóły z serwera",
    noReason: "Nie zapisano przyczyny.",
    addAnother: "Dodaj kolejną",
    backToLibraries: "Wróć do bibliotek",
    canLeave:
      "Możesz opuścić tę stronę. Import będzie trwał dalej, a lista bibliotek pokaże jego wynik.",
    toast: {
      imported: (what) => `Zaimportowano ${what}`,
      importedDetail: (done, skipped) =>
        `Zaimportowane pliki: ${formatNumber(done, "pl")}${skipped !== "0" ? `, pominięte: ${skipped}` : ""}.`,
      failed: (what) => `Nie udało się zaimportować ${what}`,
    },
    cancel: {
      cancelling: "Anulowanie po bieżącym kroku…",
      ask: (label) => `Anulować ${label}?`,
      willNotStart: "Jeszcze się nie rozpoczęło, więc nie zostanie uruchomione.",
      stopsAfterStep: "Zatrzyma się po bieżącym kroku i zachowa to, co już ukończyło.",
      confirm: "Tak, anuluj",
      keep: "Zostaw",
      failed: "Nie udało się anulować zadania.",
      forbidden: "Twoja rola w tej bibliotece nie pozwala anulować zadań.",
      ended: "Zadanie zakończyło się, zanim udało się je anulować.",
    },
    skipped: {
      title: "Pominięte pliki",
      leftOut: "Te pliki pominięto w tej wersji. Pozostałe zaimportowano.",
      firstOnly: (n) =>
        `Wyświetlono ${plural.pl(n, {
          one: "pierwszy pominięty plik",
          few: "pierwsze # pominięte pliki",
          many: "pierwszych # pominiętych plików",
        })}. Więcej plików pominięto z podobnych powodów.`,
      notes: "Zaimportowane z uwagą",
      columns: { path: "Ścieżka", problem: "Problem", result: "Wynik" },
      results: { skipped: "Pominięty" },
      find: "Znajdź plik",
      findPlaceholder: "Ścieżka lub przyczyna",
      noMatch: "Żaden plik nie pasuje",
      copyPath: "Kopiuj ścieżkę",
      pathCopied: "Skopiowano ścieżkę.",
    },
  },
);

export type JobKindKey = keyof (typeof progressMessages)["en"]["kinds"];
