import type { QueryKey } from "@tanstack/react-query";
import { useId, useState } from "react";
import { cn } from "@/shared/lib/utils";
import { arrange } from "./library-combobox/arrange";
import { Choices } from "./library-combobox/choices";
import type { LibraryComboboxProps, LibraryOption } from "./library-combobox/options";
import { type Recent, readRecent, rememberLibrary } from "./library-combobox/recent";
import { useSource } from "./library-combobox/source";
import { ChosenTags, FieldTrigger, FilterTrigger } from "./library-combobox/triggers";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";

/*
 * The library combobox (blocks-map §1 "combobox", after the free shadcnblocks Combobox Grouped 6
 * (`combobox-grouped-6`) and the grouping of Combobox Grouped 3; own code on Popover + Command):
 * one picker for every place that chooses a library (Playground, a token's scope, the jobs and
 * access-log filters, the global search). "Recent" (this browser) first, then every library, by
 * owner once there are more than 20. Typing filters; arrows, Home and End move, Enter picks,
 * Escape closes and focus goes back to the trigger. The input is a `combobox` that points at the
 * highlighted `option` with `aria-activedescendant` (cmdk); a live line says how many match.
 *
 * Data comes in from the feature (shared never fetches on its own): `options` (a list already at
 * hand), or `query` (a function from the typed text to the feature's queryOptions, asked for the
 * first time the list opens and again as the text changes).
 */

export type {
  LibraryChoices,
  LibraryChoicesQuery,
  LibraryComboboxProps,
  LibraryOption,
} from "./library-combobox/options";
export { recentLibraries } from "./library-combobox/recent";

/** What the picker holds and how a pick changes it, single or multiple. */
function useChoice<K extends QueryKey>(props: LibraryComboboxProps<K>, close: () => void) {
  const chosen: readonly string[] = props.multiple ? props.value : props.value ? [props.value] : [];
  const choose = (option: LibraryOption) => {
    if (!props.multiple) {
      rememberLibrary(option);
      props.onChange(option.id);
      close();
      return;
    }
    if (props.value.includes(option.id)) {
      props.onChange(props.value.filter((id) => id !== option.id));
      return;
    }
    // Stored for the next opening; the open list keeps its order under the pointer.
    rememberLibrary(option);
    props.onChange([...props.value, option.id]);
  };
  const clear = () => {
    if (props.multiple) {
      props.onChange([]);
      return;
    }
    props.onChange(undefined);
    close();
  };
  return { chosen, single: props.multiple ? undefined : props.value, choose, clear };
}

export function LibraryCombobox<K extends QueryKey>(props: LibraryComboboxProps<K>) {
  const { label, variant = "field", placeholder, hint, custom, children, className } = props;
  const uid = useId();
  const [open, setOpen] = useState(false);
  // Once opened, a `query` stays live (cached), so reopening shows the list at once.
  const [opened, setOpened] = useState(false);
  const [text, setText] = useState("");
  const [recent, setRecent] = useState<Recent[]>(readRecent);
  const typed = text.trim();
  const source = useSource(props, opened, typed);
  const onOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next) {
      setText("");
      return;
    }
    setOpened(true);
    setRecent(readRecent());
  };
  const { chosen, single, choose, clear } = useChoice(props, () => onOpenChange(false));
  const rows = arrange(source, recent, chosen, typed, custom);
  const find = (id: string) =>
    source.all.find((o) => o.id === id) ?? recent.find((r) => r.id === id);
  const triggerProps = {
    id: props.id ?? `${uid}-trigger`,
    chosen,
    shown: single ? (find(single) ?? { id: single }) : undefined,
  };
  const trigger =
    children ??
    (variant === "filter" ? (
      <FilterTrigger {...triggerProps} label={label} />
    ) : (
      <FieldTrigger {...triggerProps} labelId={`${uid}-label`} placeholder={placeholder} />
    ));

  const popover = (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent className="w-[min(24rem,calc(100vw-2rem))] min-w-(--radix-popover-trigger-width) p-0">
        <Choices
          label={label}
          multiple={props.multiple === true}
          open={open}
          source={source}
          rows={rows}
          chosen={chosen}
          single={single}
          text={text}
          onText={setText}
          onChoose={choose}
          onClear={clear}
        />
      </PopoverContent>
    </Popover>
  );

  if (variant === "filter" || children) {
    return <div className={cn("min-w-0", className)}>{popover}</div>;
  }
  return (
    <div className={cn("flex min-w-0 flex-col gap-2", className)}>
      <span id={`${uid}-label`} className="text-body font-medium">
        {label}
      </span>
      {popover}
      {hint && <p className="text-small text-muted-foreground">{hint}</p>}
      {props.multiple && <ChosenTags ids={props.value} find={find} onChange={props.onChange} />}
    </div>
  );
}
