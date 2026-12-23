import { useNavigate, useSearch } from "@tanstack/react-router";
import { useMessages } from "@/shared/lib/i18n";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";
import { OVERVIEW_DAYS } from "../constants";
import { overviewMessages } from "../messages";
import { daysOf, type OverviewDays, parseOverviewView } from "../model/overview";

/** The range switch in the page header: 7, 30 or 90 days, kept in the URL. */
export function RangeSwitch() {
  const t = useMessages(overviewMessages);
  const navigate = useNavigate();
  const view = parseOverviewView(useSearch({ strict: false }) as Record<string, unknown>);
  return (
    <ToggleGroup
      type="single"
      aria-label={t.range}
      value={String(daysOf(view))}
      onValueChange={(value) => {
        if (!value) return;
        const next = Number(value) as OverviewDays;
        void navigate({
          to: ".",
          search: (prev: Record<string, unknown>) => ({
            ...prev,
            days: next === 30 ? undefined : next,
          }),
          replace: true,
          resetScroll: false,
        } as never);
      }}
    >
      {OVERVIEW_DAYS.map((d) => (
        <ToggleGroupItem key={d} value={String(d)}>
          {t.days(d)}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
