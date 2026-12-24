import { CalendarRange } from "lucide-react";
import type { Language } from "@/shared/lib/i18n";
import type { TableFilter, TableParam } from "@/shared/ui/data-table/use-data-table";
import { CHANGE_LOOKS, CHANGES, WHEN_PRESETS } from "../../constants";
import { parseRange, rangeLabel } from "../../model/access-log";
import type { Messages } from "./columns";

/* The filters of the access log. */

/** The value of `when` in words: a preset's name, or the custom days. */
function whenLabel(value: string, t: Messages, language: Language): string {
  if (value in t.list.within) return t.list.within[value as keyof Messages["list"]["within"]];
  const range = parseRange(value);
  return range ? rangeLabel(range, t.list, language) : value;
}

/** The facets; `when` also lists a custom range the URL holds, so its chip names the days. */
export const filtersOf = (
  t: Messages,
  language: Language,
  when: string | undefined,
): TableFilter[] => [
  {
    id: "change",
    title: t.list.columns.change,
    options: CHANGES.map((c) => ({
      value: c,
      label: t.list.changes[c],
      icon: CHANGE_LOOKS[c].icon,
    })),
  },
  {
    id: "when",
    title: t.list.columns.when,
    single: true,
    options: [
      ...WHEN_PRESETS.map((w) => ({ value: w, label: t.list.within[w] })),
      ...(when && parseRange(when)
        ? [{ value: when, label: whenLabel(when, t, language), icon: CalendarRange }]
        : []),
    ],
  },
];

export const paramsOf = (t: Messages, everyLibrary: boolean): TableParam[] => [
  ...(everyLibrary ? [{ id: "library", title: t.list.library, mono: true }] : []),
  { id: "actor", title: t.list.actor },
  { id: "subject", title: t.list.subject },
];
