import type { ReactNode } from "react";
import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/** Strings of the library, ref and tag pickers. */
export const pickerMessages = defineMessages(
  {
    /** The library combobox (Playground, token scope, the jobs and access-log filters, search). */
    libraryPicker: {
      choose: "Choose a library…",
      find: "Find a library",
      findPlaceholder: "Find a library…",
      recent: "Recent",
      all: "All libraries",
      loading: "Loading libraries",
      failed: "Couldn't load the libraries.",
      none: "No libraries yet.",
      noMatch: (text: string) => `No library matches “${text}”.`,
      found: (n: number) => plural.en(n, { one: "# library", other: "# libraries" }),
      partial: (shown: number, total: number) =>
        `Showing ${formatNumber(shown, "en")} of ${formatNumber(total, "en")}. Type to narrow the list.`,
      typedChoice: (id: ReactNode): ReactNode => <>Use {id}</>,
      selected: (n: number) =>
        plural.en(n, { one: "# library chosen", other: "# libraries chosen" }),
      chosen: "Chosen libraries",
      remove: (id: string) => `Remove ${id}`,
      clear: "Clear",
    },
    refs: {
      filter: "Filter branches and tags",
      matches: (found: number, of: number) => `${found} of ${of} match`,
      choose: "Choose a branch or tag…",
      defaultBranch: (name: string | null | undefined) =>
        `Default branch${name ? ` (${name})` : ""}`,
      branches: (n: number) => `Branches (${n})`,
      tags: (n: number) => `Tags (${n})`,
      another: "Another ref or commit…",
      noMatch: (query: string) =>
        `Nothing matches “${query}”. Pick “Another ref or commit…” to type it.`,
      unavailable:
        "Couldn't load branches and tags. Type a version below, or leave it empty for the default branch.",
      label: "Version to import",
      loading: "Loading branches and tags",
      typedPlaceholder: "v1.4.0, release/2, or a commit SHA",
      typedLabel: "Branch, tag or commit",
      truncated:
        "Only the first 1000 branches and 1000 tags are listed. Pick “Another ref or commit…” for the rest.",
      pinned: "The version is pinned to the commit it points to today, so the docs stay exact.",
    },
    tags: {
      filter: "Filter by tag",
      count: (n: number) => String(n),
      truncated: "Showing the most used tags only.",
    },
  },
  {
    libraryPicker: {
      choose: "Wybierz bibliotekę…",
      find: "Znajdź bibliotekę",
      findPlaceholder: "Znajdź bibliotekę…",
      recent: "Ostatnio używane",
      all: "Wszystkie biblioteki",
      loading: "Wczytywanie bibliotek",
      failed: "Nie udało się wczytać bibliotek.",
      none: "Nie ma jeszcze żadnych bibliotek.",
      noMatch: (text) => `Żadna biblioteka nie pasuje do „${text}”.`,
      found: (n) => plural.pl(n, { one: "# biblioteka", few: "# biblioteki", many: "# bibliotek" }),
      partial: (shown, total) =>
        `Widoczne: ${formatNumber(shown, "pl")} z ${formatNumber(total, "pl")}. Wpisz nazwę, aby zawęzić listę.`,
      typedChoice: (id) => <>Użyj {id}</>,
      selected: (n) =>
        `Wybrano ${plural.pl(n, { one: "# bibliotekę", few: "# biblioteki", many: "# bibliotek" })}`,
      chosen: "Wybrane biblioteki",
      remove: (id) => `Usuń ${id}`,
      clear: "Wyczyść",
    },
    refs: {
      filter: "Filtruj gałęzie i tagi",
      matches: (found, of) => `Pasuje: ${formatNumber(found, "pl")} z ${formatNumber(of, "pl")}`,
      choose: "Wybierz gałąź lub tag…",
      defaultBranch: (name) => `Domyślna gałąź${name ? ` (${name})` : ""}`,
      branches: (n) => `Gałęzie (${formatNumber(n, "pl")})`,
      tags: (n) => `Tagi (${formatNumber(n, "pl")})`,
      another: "Inny ref lub commit…",
      noMatch: (query) =>
        `Nic nie pasuje do „${query}”. Wybierz „Inny ref lub commit…”, aby go wpisać.`,
      unavailable:
        "Nie udało się wczytać gałęzi i tagów. Wpisz wersję poniżej albo zostaw puste pole, aby użyć domyślnej gałęzi.",
      label: "Wersja do zaimportowania",
      loading: "Wczytywanie gałęzi i tagów",
      typedPlaceholder: "v1.4.0, release/2 lub SHA commita",
      typedLabel: "Gałąź, tag lub commit",
      truncated:
        "Na liście jest tylko pierwszych 1000 gałęzi i 1000 tagów. Pozostałe wpisz po wybraniu „Inny ref lub commit…”.",
      pinned:
        "Wersja zostaje przypięta do commita, na który dziś wskazuje, więc dokumentacja pozostaje dokładna.",
    },
    tags: {
      filter: "Filtruj według tagu",
      count: (n) => formatNumber(n, "pl"),
      truncated: "Widoczne są tylko najczęściej używane tagi.",
    },
  },
);
