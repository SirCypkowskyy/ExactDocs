import { defineMessages } from "@/shared/lib/i18n";

/** What failed on the AI page and in the account's search settings; the reason comes after it. */
export const stateMessages = defineMessages(
  {
    load: {
      roles: "Couldn't load the roles.",
      providers: "Couldn't load the providers.",
      embedding: "Couldn't load the embedding progress.",
      usage: "Couldn't load the usage.",
      modes: "Couldn't load the retrieval modes.",
      accountMode: "Couldn't load your search mode.",
    },
    save: {
      thinking: "Couldn't set the thinking level.",
      accountMode: "Couldn't save your search mode.",
      rule: "Couldn't save the rule.",
      ruleRemoval: "Couldn't remove the rule.",
    },
    check: {
      running: (name: string) => `Checking ${name}…`,
      failed: (name: string) => `Couldn't check ${name}.`,
    },
  },
  {
    load: {
      roles: "Nie udało się wczytać ról.",
      providers: "Nie udało się wczytać dostawców.",
      embedding: "Nie udało się wczytać postępu embeddingu.",
      usage: "Nie udało się wczytać zużycia.",
      modes: "Nie udało się wczytać trybów wyszukiwania.",
      accountMode: "Nie udało się wczytać Twojego trybu wyszukiwania.",
    },
    save: {
      thinking: "Nie udało się ustawić poziomu myślenia.",
      accountMode: "Nie udało się zapisać Twojego trybu wyszukiwania.",
      rule: "Nie udało się zapisać reguły.",
      ruleRemoval: "Nie udało się usunąć reguły.",
    },
    check: {
      running: (name) => `Sprawdzanie profilu ${name}…`,
      failed: (name) => `Nie udało się sprawdzić profilu ${name}.`,
    },
  },
);
