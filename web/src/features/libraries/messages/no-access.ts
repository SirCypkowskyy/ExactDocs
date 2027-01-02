import { defineMessages } from "@/shared/lib/i18n";

/** The sync badge of a library that no GitHub App reads any more. */
export const noAccessMessages = defineMessages(
  {
    label: "No access",
    whyOf: (id: string) => `Why ${id} can't be synced`,
    body: "The GitHub App that read this repository is not connected any more. The imported versions stay available, but new commits can't be read.",
    settings: "Open its repository access",
  },
  {
    label: "Brak dostępu",
    whyOf: (id) => `Dlaczego nie można zsynchronizować ${id}`,
    body: "Aplikacja GitHub App, która czytała to repozytorium, nie jest już podłączona. Zaimportowane wersje są nadal dostępne, ale nie można odczytać nowych commitów.",
    settings: "Otwórz dostęp do repozytorium",
  },
);
