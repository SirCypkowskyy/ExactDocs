import { defineMessages } from "@/shared/lib/i18n";

const code = (text: string) => <code className="font-mono text-small break-all">{text}</code>;

/**
 * The instance banner's words (operators only; `resets` is a relative time, "in 5 hours"), the
 * release check's switch on Overview, and the footer's on every page.
 */
export const messages = defineMessages(
  {
    footer: {
      nav: "About ExactDocs",
      version: "Server version",
      connect: "Connect an agent",
      docs: "Documentation",
      api: "REST API",
      openapi: "OpenAPI",
      source: "GitHub",
      license: "Apache-2.0 license",
      newTab: "(opens a new tab)",
    },
    region: "Instance notices",
    dismiss: "Dismiss",
    reindex: {
      text: () => (
        <>
          The search index needs a rebuild after the upgrade. Run {code("exactdocs reindex")} on the
          server; search keeps answering meanwhile.
        </>
      ),
      action: "Copy the command",
    },
    vectorStore: {
      text: (extension: string) => (
        <>
          Hybrid search is off: the vector store's extension, {code(extension)}, cannot be loaded.
          Searches answer with BM25 until it is installed.
        </>
      ),
      action: "Embedding status",
    },
    budget: {
      text: (window: "day" | "month", resets: string) =>
        `The instance's AI budget for ${window === "day" ? "today" : "this month"} is reached. Searches skip their paid AI steps until it resets ${resets}.`,
      action: "Usage and budgets",
    },
    release: {
      text: (version: string, running: string) =>
        `ExactDocs ${version} is out; this server runs ${running}.`,
      notes: "Release notes",
      upgrade: "How to upgrade",
    },
    releaseCheck: {
      label: "Release check",
      description:
        "Once a day, ask PyPI for the latest ExactDocs release, through the instance's outbound proxy, and tell operators here when it is newer. The request carries nothing but the ExactDocs version.",
      configured:
        "Set by update_check in the server's configuration (EXACTDOCS_UPDATE_CHECK or exactdocs.toml); change it there.",
      loadFailed: "Couldn't load this setting.",
      failed: "Couldn't save the switch, so it is back as it was.",
    },
  },
  {
    footer: {
      nav: "O ExactDocs",
      version: "Wersja serwera",
      connect: "Połącz agenta",
      docs: "Dokumentacja",
      api: "REST API",
      openapi: "OpenAPI",
      source: "GitHub",
      license: "Licencja Apache-2.0",
      newTab: "(otwiera się w nowej karcie)",
    },
    region: "Komunikaty instancji",
    dismiss: "Zamknij komunikat",
    reindex: {
      text: () => (
        <>
          Po aktualizacji indeks wyszukiwania trzeba przebudować. Uruchom{" "}
          {code("exactdocs reindex")} na serwerze; do tego czasu wyszukiwanie działa jak dotąd.
        </>
      ),
      action: "Kopiuj polecenie",
    },
    vectorStore: {
      text: (extension) => (
        <>
          Wyszukiwanie hybrydowe jest wyłączone: nie można załadować rozszerzenia magazynu wektorów,{" "}
          {code(extension)}. Do czasu jego instalacji wyszukiwania odpowiadają przez BM25.
        </>
      ),
      action: "Stan embeddingu",
    },
    budget: {
      text: (window, resets) =>
        `${window === "day" ? "Dzienny" : "Miesięczny"} budżet AI instancji został wyczerpany. Wyszukiwania pomijają płatne kroki AI, dopóki się nie odnowi (${resets}).`,
      action: "Użycie i budżety",
    },
    release: {
      text: (version, running) => `Wydano ExactDocs ${version}; ten serwer działa na ${running}.`,
      notes: "Informacje o wydaniu",
      upgrade: "Jak zaktualizować",
    },
    releaseCheck: {
      label: "Sprawdzanie wydań",
      description:
        "Raz dziennie pytaj PyPI o najnowsze wydanie ExactDocs, przez wychodzące proxy instancji, i informuj tu operatorów, gdy jest nowsze. Zapytanie nie niesie nic poza wersją ExactDocs.",
      configured:
        "Ustawione przez update_check w konfiguracji serwera (EXACTDOCS_UPDATE_CHECK lub exactdocs.toml); zmień je tam.",
      loadFailed: "Nie udało się wczytać tego ustawienia.",
      failed: "Nie udało się zapisać zmiany, więc przywrócono poprzednie ustawienie.",
    },
  },
);
