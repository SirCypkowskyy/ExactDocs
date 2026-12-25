import { useMessages } from "@/shared/lib/i18n";
import { ToggleGroup, ToggleGroupItem } from "@/shared/ui/toggle-group";
import { METRICS, PERIODS, SUBJECTS } from "../constants";
import { useChoose } from "../hooks/use-choose";
import { leaderboardMessages } from "../messages";
import type { Board } from "../model/leaderboard";

/** One segmented control whose value lives in the URL (the default is left out). */
function Choice<T extends string>({
  label,
  value,
  options,
  names,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly T[];
  names: Readonly<Record<T, string>>;
  onChange: (value: T) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span aria-hidden="true" className="text-small text-muted-foreground">
        {label}
      </span>
      <ToggleGroup
        type="single"
        aria-label={label}
        value={value}
        onValueChange={(next) => {
          if (next) onChange(next as T);
        }}
        className="flex-wrap"
      >
        {options.map((o) => (
          <ToggleGroupItem key={o} value={o}>
            {names[o]}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}

/** Subject (only while the people board is on), metric and period. */
export function BoardControls({ board, peopleOn }: { board: Board; peopleOn: boolean }) {
  const t = useMessages(leaderboardMessages);
  const choose = useChoose();
  return (
    <fieldset className="flex flex-wrap items-end gap-x-6 gap-y-3">
      <legend className="sr-only">{t.controls}</legend>
      {peopleOn && (
        <Choice
          label={t.subject}
          value={board.subject}
          options={SUBJECTS}
          names={t.subjects}
          onChange={(subject) => choose({ subject })}
        />
      )}
      <Choice
        label={t.metric}
        value={board.metric}
        options={METRICS}
        names={t.metrics}
        onChange={(metric) => choose({ metric })}
      />
      <Choice
        label={t.period}
        value={board.period}
        options={PERIODS}
        names={t.periods}
        onChange={(period) => choose({ period })}
      />
    </fieldset>
  );
}
