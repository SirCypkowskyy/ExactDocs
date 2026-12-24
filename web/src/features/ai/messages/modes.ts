import { defineMessages } from "@/shared/lib/i18n";

/** The strings of the retrieval modes: the rules of the AI page and the account's own choice. */
export const modesMessages = defineMessages(
  {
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
  },
  {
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
  },
);
