import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/** The Versions section: the add form, the table and removing a version. */
export const versionsMessages = defineMessages(
  {
    description:
      "Each version is a branch, tag or commit imported as it was. The filled station is the default.",
    add: "Add a version",
    addVersion: "Add version",
    /** The credential box when the library has one stored. */
    storedHint: {
      token:
        "Optional. Leave it empty to use the token stored for this library; a new one replaces it.",
      key: "Optional. Leave it empty to use the key stored for this library; a new one replaces it.",
    },
    newHint: "A new one is stored encrypted for this library, replacing any stored one.",
    unlisted:
      "Branches and tags of a private repository are listed with its token or key: enter it above to see them, or type a version below.",
    /** The library is read with the GitHub App: nothing to enter, for an admin or anyone else. */
    unlistedApp:
      "This library is read with the GitHub App. Only an instance admin sees its branches and tags here: type a version below.",
    /** The refusal beside it says why. */
    notListed: "Branches and tags can't be listed now: type a version below.",
    /** The way on without the GitHub App, which stays the way this library is read until then. */
    instead: { token: "Use an access token instead", ssh_key: "Use a deploy key instead" },
    sameRules: "It is imported with the same paths and tag rules as the other versions.",
    chooseRef: "Choose a branch or tag from the list, or pick “Another ref or commit…”.",
    importingToast: (ref: string) => `Importing ${ref}`,
    importingDescription: "It appears here as soon as the import finishes.",
    defaultNote: " It is the default version, so the library's default moves to another version.",
    removedNewDefault: (ref: string, next: string) =>
      `Removed ${ref}. The default version is now ${next}.`,
    removedLast: (ref: string) => `Removed ${ref}. This library has no versions left.`,
    alreadyRemoved: (ref: string) => `${ref} was already removed.`,
    removedToast: (ref: string) => `Removed ${ref}`,
    newDefault: (next: string) => `The default version is now ${next}.`,
    /** Stands in the dialog title while no version is chosen. */
    versionFallback: "version",
    loss: "Its articles disappear from browse, search and agents now.",
    /** `note`: `defaultNote` when the version is the default, else empty. */
    safe: (note: string) =>
      `Nothing in the repository changes. Content that other versions share stays available. You can add this version again.${note}`,
    confirm: "Remove version",
    table: {
      columns: {
        version: "Version",
        kind: "Kind",
        commit: "Commit",
        origin: "Origin",
        imported: "Imported",
        articles: "Articles",
        embedding: "Embedding",
        actions: "Actions",
      },
      /** A version's articles in words, where no column header names them (a phone card). */
      articles: (n: number) => plural.en(n, { one: "# article", other: "# articles" }),
      /** The embedding meter's name and tooltip. */
      embedded: (done: number, total: number) =>
        `${formatNumber(done, "en")} of ${plural.en(total, { one: "# chunk", other: "# chunks" })} embedded`,
      /** The share beside the meter on a phone card, where no header names it. */
      embeddedShare: (percent: string) => `${percent} embedded`,
      notEmbedded: "Not embedded",
      /** Why a version has no vectors, in the tooltip of "Not embedded". */
      notEmbeddedWhy: {
        noModel: "This instance has no embedding model configured.",
        aiOff: "AI is off for this library, so none of it is embedded.",
      },
      notIndexed: "Not indexed: this version has no chunks yet.",
      /** "Not indexed" on a phone card, where the dash has no tooltip to explain it. */
      notIndexedShort: "Not indexed",
      kinds: { tag: "tag", branch: "branch", commit: "commit" },
      origins: { manual: "manual", auto: "auto" },
      default: "default",
      /** Beside "default" when an owner pinned it. */
      pinned: "pinned",
      loadFailed: "Couldn't load versions.",
      empty: "No versions yet. Add one, or wait for the first import to finish.",
      find: "Find a version",
      findPlaceholder: "Ref or commit",
      kind: "Kind",
      origin: "Origin",
      imported: "Imported",
      noMatch: "No versions match.",
      noMatchBody: "Try another ref or fewer filters.",
      label: "Imported versions",
      within: {
        "24h": "Last 24 hours",
        "7d": "Last 7 days",
        "30d": "Last 30 days",
      },
      /** What the commit's copy button copies: "Copy commit SHA". */
      commitWhat: "commit SHA",
      actions: {
        browse: "Browse this version",
        copyCommit: "Copy commit SHA",
        copied: "Copied the commit SHA.",
        remove: "Remove version…",
      },
    },
  },
  {
    description:
      "Każda wersja to gałąź, tag lub commit zaimportowany w niezmienionej postaci. Wypełniona stacja oznacza wersję domyślną.",
    add: "Dodaj wersję",
    addVersion: "Dodaj wersję",
    storedHint: {
      token:
        "Opcjonalne. Zostaw puste, aby użyć tokenu zapisanego dla tej biblioteki; nowy go zastąpi.",
      key: "Opcjonalne. Zostaw puste, aby użyć klucza zapisanego dla tej biblioteki; nowy go zastąpi.",
    },
    newHint:
      "Nowy zostanie zapisany w postaci zaszyfrowanej dla tej biblioteki i zastąpi dotychczasowy.",
    unlisted:
      "Gałęzie i tagi prywatnego repozytorium są wyświetlane dopiero po podaniu jego tokenu lub klucza: wpisz go powyżej, aby je zobaczyć, albo wpisz wersję poniżej.",
    unlistedApp:
      "Tę bibliotekę odczytuje aplikacja GitHub App. Jej gałęzie i tagi widzi tutaj tylko administrator instancji: wpisz wersję poniżej.",
    notListed: "Nie można teraz wyświetlić gałęzi i tagów: wpisz wersję poniżej.",
    instead: {
      token: "Użyj zamiast tego tokenu dostępu",
      ssh_key: "Użyj zamiast tego klucza wdrożeniowego",
    },
    sameRules:
      "Zostanie zaimportowana z tymi samymi ścieżkami i regułami tagów co pozostałe wersje.",
    chooseRef: "Wybierz gałąź lub tag z listy albo wybierz „Inny ref lub commit…”.",
    importingToast: (ref) => `Importowanie ${ref}`,
    importingDescription: "Pojawi się tutaj, gdy tylko import się zakończy.",
    defaultNote: " To wersja domyślna, więc domyślną wersją biblioteki stanie się inna wersja.",
    removedNewDefault: (ref, next) => `Usunięto ${ref}. Wersja domyślna to teraz ${next}.`,
    removedLast: (ref) => `Usunięto ${ref}. W tej bibliotece nie została żadna wersja.`,
    alreadyRemoved: (ref) => `Wersja ${ref} została już usunięta.`,
    removedToast: (ref) => `Usunięto ${ref}`,
    newDefault: (next) => `Wersja domyślna to teraz ${next}.`,
    versionFallback: "wersję",
    loss: "Jej artykuły od razu znikają z przeglądania i wyszukiwania, a agenci tracą do nich dostęp.",
    safe: (note) =>
      `W repozytorium nic się nie zmienia. Treść współdzielona z innymi wersjami pozostaje dostępna. Możesz ponownie dodać tę wersję.${note}`,
    confirm: "Usuń wersję",
    table: {
      columns: {
        version: "Wersja",
        kind: "Rodzaj",
        commit: "Commit",
        origin: "Pochodzenie",
        imported: "Zaimportowano",
        articles: "Artykuły",
        embedding: "Embeddingi",
        actions: "Działania",
      },
      articles: (n) => plural.pl(n, { one: "# artykuł", few: "# artykuły", many: "# artykułów" }),
      embedded: (done, total) =>
        `Embeddingi: ${formatNumber(done, "pl")} z ${plural.pl(total, {
          one: "# fragmentu",
          few: "# fragmentów",
          many: "# fragmentów",
        })}`,
      embeddedShare: (percent) => `embeddingi: ${percent}`,
      notEmbedded: "Bez embeddingów",
      notEmbeddedWhy: {
        noModel: "Ta instancja nie ma skonfigurowanego modelu embeddingów.",
        aiOff: "AI jest wyłączone dla tej biblioteki, więc nic z niej nie trafia do embeddingów.",
      },
      notIndexed: "Nie zaindeksowano: ta wersja nie ma jeszcze fragmentów.",
      notIndexedShort: "Nie zaindeksowano",
      kinds: { tag: "tag", branch: "gałąź", commit: "commit" },
      origins: { manual: "ręcznie", auto: "automatycznie" },
      default: "domyślna",
      pinned: "przypięta",
      loadFailed: "Nie udało się wczytać wersji.",
      empty:
        "Nie ma jeszcze żadnych wersji. Dodaj wersję albo poczekaj, aż zakończy się pierwszy import.",
      find: "Znajdź wersję",
      findPlaceholder: "Ref lub commit",
      kind: "Rodzaj",
      origin: "Pochodzenie",
      imported: "Zaimportowano",
      noMatch: "Żadna wersja nie pasuje.",
      noMatchBody: "Spróbuj innego refa albo mniejszej liczby filtrów.",
      label: "Zaimportowane wersje",
      within: {
        "24h": "Ostatnie 24 godziny",
        "7d": "Ostatnie 7 dni",
        "30d": "Ostatnie 30 dni",
      },
      commitWhat: "SHA commita",
      actions: {
        browse: "Przeglądaj tę wersję",
        copyCommit: "Kopiuj SHA commita",
        copied: "Skopiowano SHA commita.",
        remove: "Usuń wersję…",
      },
    },
  },
);
