import type { ReactNode } from "react";
import { defineMessages } from "@/shared/lib/i18n";
import { pickerMessages } from "./messages/pickers";
import { sourceMessages } from "./messages/sources";
import { tableMessages } from "./messages/tables";

/** Strings of the shared components (tables, credential and path fields, the ref picker, toasts). */
export const messages = defineMessages(
  {
    ...tableMessages.en,
    confirm: {
      typeToConfirm: (phrase: ReactNode): ReactNode => <>Type {phrase} to confirm</>,
      working: "Working…",
    },
    breadcrumb: {
      label: "Breadcrumb",
      more: "More",
    },
    command: {
      empty: "No results.",
    },
    ...pickerMessages.en,
    ...sourceMessages.en,
    help: {
      button: "Help",
      close: "Close the guide",
      back: "Back",
      next: "Next",
      done: "Got it",
      step: (n: number, total: number) => `${n} of ${total}`,
      guide: "Read about this in the guide",
      newTab: "(opens in a new tab)",
    },
    toasts: {
      region: "Notifications",
      close: "Close toast",
    },
    /** How a search ran (`RetrievalLine`): who chose the mode, and each step by name. */
    retrieval: {
      label: "How this search ran",
      insteadOf: (wanted: ReactNode) => <>instead of {wanted}</>,
      source: {
        call: "the mode this search asked for",
        account: "your account's setting",
        library: "the library's setting",
        instance: "the instance's setting",
        default: "the default mode",
      },
      steps: {
        full_text: "full-text",
        vectors: "vectors",
        fusion: "fusion",
        hyde: "HyDE",
        explorer: "agent",
        answer_cache: "answer cache",
        rerank: "reranker",
        judge: "LLM judge",
      },
    },
  },
  {
    ...tableMessages.pl,
    confirm: {
      typeToConfirm: (phrase) => <>Wpisz {phrase}, aby potwierdzić</>,
      working: "Trwa…",
    },
    breadcrumb: {
      label: "Ścieżka nawigacji",
      more: "Więcej",
    },
    command: {
      empty: "Brak wyników.",
    },
    ...pickerMessages.pl,
    ...sourceMessages.pl,
    help: {
      button: "Pomoc",
      close: "Zamknij przewodnik",
      back: "Wstecz",
      next: "Dalej",
      done: "Rozumiem",
      step: (n, total) => `${n} z ${total}`,
      guide: "Przeczytaj o tym w dokumentacji (po angielsku)",
      newTab: "(otwiera się w nowej karcie)",
    },
    toasts: {
      region: "Powiadomienia",
      close: "Zamknij powiadomienie",
    },
    retrieval: {
      label: "Jak przebiegło to wyszukiwanie",
      insteadOf: (wanted) => <>zamiast {wanted}</>,
      source: {
        call: "tryb wybrany w tym wyszukiwaniu",
        account: "ustawienie Twojego konta",
        library: "ustawienie biblioteki",
        instance: "ustawienie instancji",
        default: "tryb domyślny",
      },
      steps: {
        full_text: "pełnotekstowe",
        vectors: "wektory",
        fusion: "fuzja",
        hyde: "HyDE",
        explorer: "agent",
        answer_cache: "pamięć odpowiedzi",
        rerank: "reranker",
        judge: "sędzia LLM",
      },
    },
  },
);
