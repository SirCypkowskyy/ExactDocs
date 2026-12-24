import { Check } from "lucide-react";
import { cn } from "@/shared/lib/utils";
import { CommandItem } from "../command";
import { LibraryMark } from "../library-mark";
import type { LibraryOption } from "./options";

/* One library in the list. */

const repoOf = (id: string) => id.split("/").filter(Boolean)[1] ?? id;

/** The title, when it says more than the repository's name. */
const titleOf = ({ id, title }: LibraryOption) =>
  title && ![id, repoOf(id)].some((same) => same.toLowerCase() === title.toLowerCase())
    ? title
    : undefined;

export function OptionRow({
  option,
  value,
  on,
  multiple,
  onSelect,
}: {
  option: LibraryOption;
  value: string;
  on: boolean;
  multiple: boolean;
  onSelect: () => void;
}) {
  const title = titleOf(option);
  return (
    <CommandItem value={value} aria-checked={on} onSelect={onSelect} className="gap-2.5">
      {multiple && <Box checked={on} />}
      <LibraryMark id={option.id} logo={option.logo} size="sm" />
      <span className="flex min-w-0 flex-1 items-baseline gap-2">
        <span className="min-w-0 truncate font-mono text-mono">{option.id}</span>
        {title && " "}
        {title && (
          <span className="min-w-0 shrink-[2] truncate text-small text-muted-foreground">
            {title}
          </span>
        )}
      </span>
      {option.detail !== undefined && <Detail option={option} />}
      {!multiple && (
        <Check
          aria-hidden="true"
          className={cn("ml-auto size-4 text-foreground!", !on && "invisible")}
        />
      )}
    </CommandItem>
  );
}

/** A row's count at its end, read out in words. */
function Detail({ option }: { option: LibraryOption }) {
  return (
    <span className="num ml-auto shrink-0 text-small text-muted-foreground">
      <span aria-hidden={option.detailLabel ? true : undefined}>{option.detail}</span>
      {option.detailLabel && <span className="sr-only">, {option.detailLabel}</span>}
    </span>
  );
}

/** A multiple choice's tick box, as in the faceted filters. */
function Box({ checked }: { checked: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-4 flex-none items-center justify-center rounded-sm border transition-colors duration-(--dur-fast)",
        checked
          ? "border-selection bg-selection text-route-foreground"
          : "border-muted-foreground bg-background",
      )}
    >
      {checked && <Check className="size-3! text-route-foreground!" strokeWidth={3} />}
    </span>
  );
}
