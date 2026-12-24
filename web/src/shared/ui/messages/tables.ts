import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

type SortDirection = false | "asc" | "desc";

/** What a progress count counts. */
type ProgressUnit = "files" | "chunks" | "versions" | "steps";

/** Strings of the tables, v1 and v2. */
export const tableMessages = defineMessages(
  {
    table: {
      sortBy: (column: string, dir: SortDirection) =>
        `Sort by ${column}${dir ? `, sorted ${dir === "asc" ? "ascending" : "descending"}` : ""}`,
      columns: "Columns",
      showColumns: "Show columns",
      showing: (shown: number, total: number) => `Showing ${shown} of ${total}`,
      loadMore: "Load more",
    },
    /** DataTable v2: pagination, toolbar, row actions, states and cells. */
    dataTable: {
      pagination: "Pagination",
      range: (from: number, to: number, total: number) =>
        `${formatNumber(from, "en")}–${formatNumber(to, "en")} of ${formatNumber(total, "en")}`,
      rowsPerPage: "Rows per page",
      pageOf: (page: number, count: number) =>
        `Page ${formatNumber(page, "en")} of ${formatNumber(count, "en")}`,
      firstPage: "First page",
      previousPage: "Previous page",
      nextPage: "Next page",
      lastPage: "Last page",
      page: (page: number) => `Page ${formatNumber(page, "en")}`,
      outOfReach: (what: string, last: number) =>
        `${what} (out of reach: jumps stop at page ${formatNumber(last, "en")}; go on with Next page)`,
      jumpsStop: (last: number) =>
        `Jumps stop at page ${formatNumber(last, "en")}; later pages open with Next page.`,
      filters: "Filters",
      activeFilters: "Active filters",
      filterSelected: (title: string, n: number) =>
        n ? `${title}, ${formatNumber(n, "en")} selected` : title,
      filterOptions: (title: string) => `Filter the ${title.toLowerCase()} options`,
      chip: (title: string, value: string) => `${title}: ${value}`,
      removeFilter: (chip: string) => `Remove filter ${chip}`,
      clearFacet: "Clear",
      clearAll: "Clear all",
      clearFilters: "Clear filters",
      noOptions: "No matches",
      search: "Search",
      moreActions: (row: string) => `More actions for ${row}`,
      actions: "Actions",
      empty: "Nothing here yet.",
      noMatchTitle: "Nothing matches",
      noMatch: "Nothing matches these filters.",
      loadFailed: "Couldn't load this list.",
      loading: "Loading",
      busy: "Updating",
      copy: (what: string) => `Copy ${what}`,
      copied: (what: string) => `Copied ${what}.`,
      progress: (done: number, total: number, unit: ProgressUnit) =>
        `${formatNumber(done, "en")} / ${plural.en(total, {
          one: `# ${unit.slice(0, -1)}`,
          other: `# ${unit}`,
        })}`,
      progressLabel: (what: string) => `Progress of ${what}`,
      pending: "Not started",
    },
  },
  {
    table: {
      sortBy: (column, dir) =>
        `Sortuj według: ${column}${dir ? `, sortowanie ${dir === "asc" ? "rosnące" : "malejące"}` : ""}`,
      columns: "Kolumny",
      showColumns: "Pokaż kolumny",
      showing: (shown, total) =>
        `Wyświetlono ${formatNumber(shown, "pl")} z ${formatNumber(total, "pl")}`,
      loadMore: "Wczytaj więcej",
    },
    dataTable: {
      pagination: "Stronicowanie",
      range: (from, to, total) =>
        `${formatNumber(from, "pl")}–${formatNumber(to, "pl")} z ${formatNumber(total, "pl")}`,
      rowsPerPage: "Wierszy na stronie",
      pageOf: (page, count) => `Strona ${formatNumber(page, "pl")} z ${formatNumber(count, "pl")}`,
      firstPage: "Pierwsza strona",
      previousPage: "Poprzednia strona",
      nextPage: "Następna strona",
      lastPage: "Ostatnia strona",
      page: (page) => `Strona ${formatNumber(page, "pl")}`,
      outOfReach: (what, last) =>
        `${what} (poza zasięgiem: skoki kończą się na stronie ${formatNumber(last, "pl")}; dalej przejdź przyciskiem „Następna strona”)`,
      jumpsStop: (last) =>
        `Skoki kończą się na stronie ${formatNumber(last, "pl")}; dalsze strony otwiera przycisk „Następna strona”.`,
      filters: "Filtry",
      activeFilters: "Aktywne filtry",
      filterSelected: (title, n) => (n ? `${title}, wybrano: ${formatNumber(n, "pl")}` : title),
      filterOptions: (title) => `Filtruj opcje: ${title.toLowerCase()}`,
      chip: (title, value) => `${title}: ${value}`,
      removeFilter: (chip) => `Usuń filtr ${chip}`,
      clearFacet: "Wyczyść",
      clearAll: "Wyczyść wszystko",
      clearFilters: "Wyczyść filtry",
      noOptions: "Brak dopasowań",
      search: "Szukaj",
      moreActions: (row) => `Więcej opcji: ${row}`,
      actions: "Akcje",
      empty: "Nic tu jeszcze nie ma.",
      noMatchTitle: "Nic nie pasuje",
      noMatch: "Nic nie pasuje do tych filtrów.",
      loadFailed: "Nie udało się wczytać tej listy.",
      loading: "Wczytywanie",
      busy: "Odświeżanie",
      copy: (what) => `Kopiuj: ${what}`,
      copied: (what) => `Skopiowano: ${what}.`,
      progress: (done, total, unit) => {
        const forms = {
          files: { one: "# pliku", few: "# plików", many: "# plików" },
          chunks: { one: "# fragmentu", few: "# fragmentów", many: "# fragmentów" },
          versions: { one: "# wersji", few: "# wersji", many: "# wersji" },
          steps: { one: "# kroku", few: "# kroków", many: "# kroków" },
        }[unit];
        return `${formatNumber(done, "pl")} / ${plural.pl(total, forms)}`;
      },
      progressLabel: (what) => `Postęp: ${what}`,
      pending: "Nie rozpoczęto",
    },
  },
);
