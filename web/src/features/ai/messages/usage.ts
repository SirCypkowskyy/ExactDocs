import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/** The strings of the usage and budgets of the AI models. */
export const usageMessages = defineMessages(
  {
    usage: {
      title: "Usage and budgets",
      description:
        "What AI calls spent today and this month (UTC), and what is left of each budget. A used-up budget skips the paid step; searches still answer.",
      searchesPerMinute: "LLM searches per minute per caller: ",
      notLimited: "not limited",
      table: "Usage table",
      scope: "Scope",
      today: "Today",
      thisMonth: "This month",
      budgets: "Budgets",
      /** The table's filters: the kind of scope, and where it stands against its budgets. */
      kind: "Kind",
      budgetFilter: "Budget",
      scopeKinds: {
        instance: "Instance",
        embedding: "Embedding runs",
        library: "Libraries",
        user: "Accounts",
      },
      budgetStates: {
        reached: "Used up",
        near: "Near the limit",
        within: "Within budget",
        none: "No budget",
      },
      find: "Find a scope",
      findPlaceholder: "A library or an account",
      noMatch: "No scope matches",
      empty: "Nothing has been spent yet",
      scopes: {
        instance: "The instance",
        embedding: "Embedding runs",
        library: (id: string) => `Library ${id}`,
        account: (id: string) => `Account ${id}`,
      },
      /** "3,000 tokens (+1,200 local, not budgeted) · 3 calls, 1 unpriced". */
      spent: (tokens: number, local: number, calls: number, unpriced: number) =>
        `${plural.en(tokens, { one: "# token", other: "# tokens" })}${local ? ` (+${formatNumber(local, "en")} local, not budgeted)` : ""} · ${plural.en(calls, { one: "# call", other: "# calls" })}${unpriced ? `, ${formatNumber(unpriced, "en")} unpriced` : ""}`,
      usdLeft: (left: string, limit: string) => `${left} of ${limit} left`,
      tokensLeft: (left: number, limit: number) =>
        `${formatNumber(left, "en")} of ${formatNumber(limit, "en")} tokens left`,
      budget: (window: "day" | "month", parts: string) =>
        `${window === "day" ? "Today" : "This month"}: ${parts}`,
      reachedUntil: (when: string) => ` · reached until ${when}`,
      used: (window: "day" | "month") =>
        `${window === "day" ? "Today's" : "This month's"} budget used`,
      tokens: (n: number) => plural.en(n, { one: "# token", other: "# tokens" }),
      ownBudget: (own: string) =>
        `The instance limit is lower than the library's own budget (${own}), so it applies.`,
    },
  },
  {
    usage: {
      title: "Zużycie i budżety",
      description:
        "Ile wydały wywołania AI dziś i w tym miesiącu (UTC) oraz ile zostało z każdego budżetu. Po wyczerpaniu budżetu płatny krok jest pomijany; wyszukiwanie nadal odpowiada.",
      searchesPerMinute: "Wyszukiwania LLM na minutę dla jednego wywołującego: ",
      notLimited: "bez limitu",
      table: "Tabela zużycia",
      scope: "Zakres",
      today: "Dziś",
      thisMonth: "Ten miesiąc",
      budgets: "Budżety",
      kind: "Rodzaj",
      budgetFilter: "Budżet",
      scopeKinds: {
        instance: "Instancja",
        embedding: "Przebiegi embeddingu",
        library: "Biblioteki",
        user: "Konta",
      },
      budgetStates: {
        reached: "Wyczerpany",
        near: "Blisko limitu",
        within: "W ramach budżetu",
        none: "Bez budżetu",
      },
      find: "Znajdź zakres",
      findPlaceholder: "Biblioteka lub konto",
      noMatch: "Żaden zakres nie pasuje",
      empty: "Jeszcze nic nie wydano",
      scopes: {
        instance: "Instancja",
        embedding: "Przebiegi embeddingu",
        library: (id) => `Biblioteka ${id}`,
        account: (id) => `Konto ${id}`,
      },
      spent: (tokens, local, calls, unpriced) =>
        `${plural.pl(tokens, { one: "# token", few: "# tokeny", many: "# tokenów" })}${local ? ` (+${formatNumber(local, "pl")} lokalnie, poza budżetem)` : ""} · ${plural.pl(calls, { one: "# wywołanie", few: "# wywołania", many: "# wywołań" })}${unpriced ? `, bez wyceny: ${formatNumber(unpriced, "pl")}` : ""}`,
      usdLeft: (left, limit) => `zostało ${left} z ${limit}`,
      tokensLeft: (left, limit) =>
        `zostało ${formatNumber(left, "pl")} z ${plural.pl(limit, { one: "# tokena", few: "# tokenów", many: "# tokenów" })}`,
      budget: (window, parts) => `${window === "day" ? "Dziś" : "W tym miesiącu"}: ${parts}`,
      reachedUntil: (when) => ` · wyczerpany do ${when}`,
      used: (window) =>
        window === "day"
          ? "Wykorzystanie dzisiejszego budżetu"
          : "Wykorzystanie budżetu na ten miesiąc",
      tokens: (n) => plural.pl(n, { one: "# token", few: "# tokeny", many: "# tokenów" }),
      ownBudget: (own) =>
        `Limit instancji jest niższy niż własny budżet biblioteki (${own}), więc to on obowiązuje.`,
    },
  },
);
