import { defineMessages, formatNumber } from "@/shared/lib/i18n";

/** Words more than one settings section says the same way. */
export const sharedMessages = defineMessages(
  {
    saved: "Saved.",
    /** The first refs of a long list, and how many more there are. */
    andMore: (list: string, more: number) =>
      more > 0 ? `${list}, and ${formatNumber(more, "en")} more` : list,
    accessFailed: "Couldn't check whether the repository is private.",
  },
  {
    saved: "Zapisano.",
    andMore: (list, more) => (more > 0 ? `${list} i jeszcze ${formatNumber(more, "pl")}` : list),
    accessFailed: "Nie udało się sprawdzić, czy repozytorium jest prywatne.",
  },
);
