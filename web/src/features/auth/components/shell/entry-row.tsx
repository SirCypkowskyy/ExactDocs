import type { Entry } from "./places";

/** One row of a panel or of the phone's accordion: icon, name, one line on what is there. */
export function EntryRow({ entry }: { entry: Entry }) {
  const Icon = entry.icon;
  return (
    <>
      <Icon
        aria-hidden="true"
        data-icon-motion={entry.motion}
        className="mt-0.5 size-[1.125rem] flex-none text-foreground"
      />
      <span className="grid gap-0.5">
        <span className="font-medium text-foreground">{entry.label}</span>
        <span className="text-small text-muted-foreground">{entry.description}</span>
      </span>
    </>
  );
}
