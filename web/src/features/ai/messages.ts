import { aiLabels } from "@/shared/lib/ai-queries";
import { defineMessages, formatNumber, plural } from "@/shared/lib/i18n";

/*
 * The instance AI page's strings: providers and roles, embedding progress, usage and budgets.
 * Profile names, models, URLs and the server's reasons stay as they came.
 */

const money = {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
} as const;

export const messages = defineMessages(
  {
    usd: (n: number) => formatNumber(n, "en", money),
    count: (n: number) => formatNumber(n, "en"),
    /** Each model role and thinking level, in the words every screen uses (shared/lib). */
    roles: aiLabels.en.roles,
    thinkingLevels: aiLabels.en.thinking,
    page: {
      title: "AI",
      description:
        "The providers and models this instance uses, how far embedding has got, and what AI calls spent. Keys are never shown.",
    },
    providers: {
      title: "Providers and roles",
      description:
        "Each role is a model of a provider profile. Check a profile to make one small call per role that uses it.",
      loadingRoles: "Loading the roles",
      loading: "Loading the providers",
      noneTitle: "No provider is configured",
      none: "Searches use BM25 and nothing leaves the instance. Add a provider profile to the instance configuration to turn on embeddings or an LLM.",
      llms: " (the LLM's)",
      noProfile: " (its profile does not exist)",
      notSet: "Not set",
      notSetHint:
        "A role that is not set has no model yet: choose it in the instance configuration.",
      key: {
        sealed: "Key stored, sealed",
        file: "Key read from a file",
        environment: "Key from the environment",
        none: "No key",
      },
      fromConfiguration: "Configuration (read-only)",
      fromApi: "Added over the API",
      usedFor: (roles: string) => `Used for: ${roles}`,
      unused: "No instance role uses it.",
      check: "Check",
      checkLabel: (name: string) => `Check ${name}`,
      checkStatus: (name: string) => `${name} check`,
      allPassed: (name: string) => `${name}: every check passed`,
      someFailed: (name: string, failed: number, total: number) =>
        `${name}: ${failed} of ${total} checks failed`,
      model: "Model",
      ok: "OK. ",
      failed: "Failed. ",
      callFailed: "The call failed.",
      answered: (ms: number, servedModel: string | null, dimensions: number | null) =>
        `Answered in ${ms} ms${servedModel ? ` by ${servedModel}` : ""}${dimensions ? `, ${dimensions} dimensions` : ""}`,
    },
    thinking: {
      label: { llm: "LLM thinking", judge: "Judge thinking" },
      set: (role: "llm" | "judge", level: string) =>
        `${role === "llm" ? "LLM" : "Judge"} thinking set to ${level.toLowerCase()}`,
      reset: (role: "llm" | "judge") =>
        `${role === "llm" ? "LLM" : "Judge"} thinking back to the default`,
      configured: (role: "llm" | "judge") =>
        `Set in the configuration (EXACTDOCS_AI__${role.toUpperCase()}__THINKING).`,
      hint: aiLabels.en.thinkingHint,
      unsupported: (reason: string) =>
        `Its model takes no thinking level, so its calls leave it out: ${reason}.`,
      inherited: (level: string) => `The LLM's level (${level})`,
      providerDefault: "The provider's default",
    },
    embedding: {
      title: "Embedding",
      description:
        "Every version of a library with AI on is embedded in the background. While a new model embeds, the old space keeps answering.",
      loading: "Loading the embedding progress",
      model: "Model:",
      noModel: "none configured",
      emptyTitle: "Nothing has been embedded yet",
      empty: "Embedding starts when a library has AI on and a model is set for the embedding role.",
      space: (id: number, model: string) => `Space ${id}: ${model}`,
      searched: "Searched",
      building: "Building",
      current: "Configured model",
      retiring: "Retired once the new one is done",
      dimensions: (n: number) => `${n} dimensions`,
      created: (when: string) => `created ${when}`,
      progressLabel: (space: string) => `${space} progress`,
      progress: (
        done: number,
        chunksEmbedded: number,
        chunks: number,
        versionsEmbedded: number,
        versions: number,
      ) =>
        `${done}%: ${formatNumber(chunksEmbedded, "en")} of ${formatNumber(chunks, "en")} chunks, ${formatNumber(versionsEmbedded, "en")} of ${formatNumber(versions, "en")} versions`,
    },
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
    /** A failed read or check, in words. */
    modes: {
      title: "Retrieval modes",
      description:
        "Which mode searches run in when a call names none, which modes this instance can run, and who may use them.",
      loading: "Loading the retrieval modes",
      instance: "Instance default",
      instanceHint:
        "Set with EXACTDOCS_AI__MODE, or mode under [ai] in the configuration file. A library's mode and an account's own come before it.",
      best: "The best mode available",
      bestHint: "BM25, until the benchmark makes another mode the default.",
      rulesTitle: "Who may use which mode",
      rulesNote:
        "An account that no rule matches may use every mode. One that rules match may use every mode they list, and always BM25. A call for another mode is refused; a default it may not use falls back.",
      none: "No rule yet: every account may use every mode.",
      listLabel: "Mode rules",
      kind: { role: "Role", group: "Group" },
      roleNames: { user: "User accounts", admin: "Operators" },
      configured: "Configuration file",
      edit: (subject: string) => `Change the rule of ${subject}`,
      remove: (subject: string) => `Remove the rule of ${subject}`,
      add: "Add a rule",
      formTitle: "A rule",
      ruleFor: "The rule is for",
      role: "Account role",
      group: "Group name",
      groupHint:
        "As ExactDocs stores it, with the provider's prefix: the name a library's sharing page uses.",
      groupMissing: "Name the group.",
      allowed: "Modes they may use",
      allowedHint: "Modes that cannot run on this instance yet cannot be ticked.",
      save: "Save rule",
      saved: (subject: string) => `Saved the rule of ${subject}`,
      removeTitle: (subject: string) => `Remove the rule of ${subject}?`,
      removeBody: "It stops limiting anyone at their next search.",
      removed: (subject: string) => `Removed the rule of ${subject}`,
    },
    account: {
      title: "Your search mode",
      description:
        "The mode your searches use when a call names none, in the web UI and through your API tokens. A call can still ask for another mode you may use.",
      loading: "Loading your search mode",
      legend: "Your default mode",
      inherit: "No default of my own",
      inheritHint: "The library's mode applies, else the instance's.",
      limited: "An operator limits which modes your account may use.",
      effective: (mode: string) =>
        `Your searches use ${mode} now, on a library with no mode of its own.`,
      fellBack: {
        mode_not_allowed:
          "Your account may no longer use the mode that was set, so the next one answers.",
        other: "The mode that was set can't run now, so the next one answers.",
      },
      saved: (mode: string) => `Your searches now default to ${mode}`,
      cleared: "Your searches follow the library's mode again",
    },
    errors: {
      offline: "Can't reach the server. Check your connection.",
      sessionEnded: "Your session ended. Sign in again.",
      adminsOnly: "Only admins can see the instance's AI settings.",
      other: (status: number) =>
        `Something went wrong on the server (${status}). Try again in a moment.`,
    },
  },
  {
    usd: (n) => formatNumber(n, "pl", money),
    count: (n) => formatNumber(n, "pl"),
    roles: aiLabels.pl.roles,
    thinkingLevels: aiLabels.pl.thinking,
    page: {
      title: "AI",
      description:
        "Dostawcy i modele używane przez tę instancję, postęp embeddingu i koszty wywołań AI. Klucze nigdy nie są wyświetlane.",
    },
    providers: {
      title: "Dostawcy i role",
      description:
        "Każda rola to model z profilu dostawcy. Sprawdzenie profilu wykonuje jedno małe wywołanie dla każdej roli, która go używa.",
      loadingRoles: "Wczytywanie ról",
      loading: "Wczytywanie dostawców",
      noneTitle: "Nie skonfigurowano żadnego dostawcy",
      none: "Wyszukiwanie używa BM25 i nic nie opuszcza instancji. Dodaj profil dostawcy do konfiguracji instancji, aby włączyć embeddingi lub LLM.",
      llms: " (z roli LLM)",
      noProfile: " (jego profil nie istnieje)",
      notSet: "Nie ustawiono",
      notSetHint:
        "Rola, która nie jest ustawiona, nie ma jeszcze modelu: wybierz go w konfiguracji instancji.",
      key: {
        sealed: "Klucz zapisany, zaszyfrowany",
        file: "Klucz odczytywany z pliku",
        environment: "Klucz ze zmiennej środowiskowej",
        none: "Brak klucza",
      },
      fromConfiguration: "Konfiguracja (tylko do odczytu)",
      fromApi: "Dodany przez API",
      usedFor: (roles) => `Używany w rolach: ${roles}`,
      unused: "Nie używa go żadna rola instancji.",
      check: "Sprawdź",
      checkLabel: (name) => `Sprawdź ${name}`,
      checkStatus: (name) => `Sprawdzenie ${name}`,
      allPassed: (name) => `${name}: wszystkie sprawdzenia przebiegły pomyślnie`,
      someFailed: (name, failed, total) =>
        `${name} – nieudane sprawdzenia: ${formatNumber(failed, "pl")} z ${formatNumber(total, "pl")}`,
      model: "Model",
      ok: "OK. ",
      failed: "Błąd. ",
      callFailed: "Wywołanie nie powiodło się.",
      answered: (ms, servedModel, dimensions) =>
        `Odpowiedź w ${formatNumber(ms, "pl")} ms${servedModel ? `, model ${servedModel}` : ""}${dimensions ? `, ${plural.pl(dimensions, { one: "# wymiar", few: "# wymiary", many: "# wymiarów" })}` : ""}`,
    },
    thinking: {
      label: { llm: "Myślenie LLM", judge: "Myślenie sędziego" },
      set: (role, level) =>
        `${role === "llm" ? "Myślenie LLM" : "Myślenie sędziego"} ustawione na poziom „${level.toLowerCase()}”`,
      reset: (role) =>
        `${role === "llm" ? "Myślenie LLM" : "Myślenie sędziego"} przywrócone do domyślnego`,
      configured: (role) =>
        `Ustawiony w konfiguracji (EXACTDOCS_AI__${role.toUpperCase()}__THINKING).`,
      hint: aiLabels.pl.thinkingHint,
      unsupported: (reason) =>
        `Model tej roli nie przyjmuje poziomu myślenia, więc wywołania go pomijają: ${reason}.`,
      inherited: (level) => `Poziom roli LLM (${level})`,
      providerDefault: "Domyślny poziom dostawcy",
    },
    embedding: {
      title: "Embedding",
      description:
        "Każda wersja biblioteki z włączonym AI jest w tle przetwarzana na embeddingi. Dopóki trwa embedding nowym modelem, odpowiada stara przestrzeń.",
      loading: "Wczytywanie postępu embeddingu",
      model: "Model:",
      noModel: "nie skonfigurowano",
      emptyTitle: "Jeszcze nic nie przetworzono na embeddingi",
      empty:
        "Embedding rusza, gdy biblioteka ma włączone AI, a dla roli embeddingu ustawiono model.",
      space: (id, model) => `Przestrzeń ${id}: ${model}`,
      searched: "Przeszukiwana",
      building: "W budowie",
      current: "Skonfigurowany model",
      retiring: "Zostanie wycofana po ukończeniu nowej",
      dimensions: (n) => plural.pl(n, { one: "# wymiar", few: "# wymiary", many: "# wymiarów" }),
      created: (when) => `utworzona ${when}`,
      progressLabel: (space) => `Postęp: ${space}`,
      progress: (done, chunksEmbedded, chunks, versionsEmbedded, versions) =>
        `${done}%: ${formatNumber(chunksEmbedded, "pl")} z ${plural.pl(chunks, { one: "# fragmentu", few: "# fragmentów", many: "# fragmentów" })}, ${formatNumber(versionsEmbedded, "pl")} z ${formatNumber(versions, "pl")} wersji`,
    },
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
    modes: {
      title: "Tryby wyszukiwania",
      description:
        "W jakim trybie działają wyszukiwania, gdy wywołanie go nie podaje, które tryby ta instancja może uruchomić i kto może ich używać.",
      loading: "Wczytywanie trybów wyszukiwania",
      instance: "Domyślny dla instancji",
      instanceHint:
        "Ustawiany przez EXACTDOCS_AI__MODE albo mode w sekcji [ai] pliku konfiguracyjnego. Tryb biblioteki i własny tryb konta mają przed nim pierwszeństwo.",
      best: "Najlepszy dostępny tryb",
      bestHint: "BM25, dopóki benchmark nie uczyni domyślnym innego trybu.",
      rulesTitle: "Kto może używać którego trybu",
      rulesNote:
        "Konto, do którego nie pasuje żadna reguła, może używać każdego trybu. Konto, do którego pasują reguły, może używać każdego trybu z tych reguł i zawsze BM25. Wywołanie z innym trybem jest odrzucane, a niedozwolony tryb domyślny ustępuje następnemu.",
      none: "Brak reguł: każde konto może używać każdego trybu.",
      listLabel: "Reguły trybów",
      kind: { role: "Rola", group: "Grupa" },
      roleNames: { user: "Konta użytkowników", admin: "Operatorzy" },
      configured: "Plik konfiguracyjny",
      edit: (subject) => `Zmień regułę: ${subject}`,
      remove: (subject) => `Usuń regułę: ${subject}`,
      add: "Dodaj regułę",
      formTitle: "Reguła",
      ruleFor: "Reguła dotyczy",
      role: "Rola konta",
      group: "Nazwa grupy",
      groupHint:
        "Tak, jak przechowuje ją ExactDocs, z prefiksem dostawcy: nazwa używana na stronie udostępniania biblioteki.",
      groupMissing: "Podaj nazwę grupy.",
      allowed: "Tryby, których mogą używać",
      allowedHint: "Trybów, których ta instancja nie może jeszcze uruchomić, nie da się zaznaczyć.",
      save: "Zapisz regułę",
      saved: (subject) => `Zapisano regułę: ${subject}`,
      removeTitle: (subject) => `Usunąć regułę: ${subject}?`,
      removeBody: "Przestanie kogokolwiek ograniczać przy następnym wyszukiwaniu.",
      removed: (subject) => `Usunięto regułę: ${subject}`,
    },
    account: {
      title: "Twój tryb wyszukiwania",
      description:
        "Tryb, którego używają Twoje wyszukiwania, gdy wywołanie go nie podaje, w interfejsie i przez Twoje tokeny API. Wywołanie może nadal poprosić o inny tryb, którego możesz używać.",
      loading: "Wczytywanie Twojego trybu wyszukiwania",
      legend: "Twój tryb domyślny",
      inherit: "Bez własnego trybu domyślnego",
      inheritHint: "Obowiązuje tryb biblioteki, a gdy go nie ma, tryb instancji.",
      limited: "Operator ogranicza tryby, których może używać Twoje konto.",
      effective: (mode) =>
        `Twoje wyszukiwania używają teraz trybu ${mode} w bibliotece bez własnego trybu.`,
      fellBack: {
        mode_not_allowed:
          "Twoje konto nie może już używać ustawionego trybu, więc odpowiada następny.",
        other: "Ustawiony tryb nie może teraz działać, więc odpowiada następny.",
      },
      saved: (mode) => `Twoje wyszukiwania domyślnie używają teraz trybu ${mode}`,
      cleared: "Twoje wyszukiwania znów używają trybu biblioteki",
    },
    errors: {
      offline: "Nie można połączyć się z serwerem. Sprawdź połączenie.",
      sessionEnded: "Twoja sesja wygasła. Zaloguj się ponownie.",
      adminsOnly: "Tylko administratorzy widzą ustawienia AI instancji.",
      other: (status) =>
        `Coś poszło nie tak po stronie serwera (${status}). Spróbuj ponownie za chwilę.`,
    },
  },
);
