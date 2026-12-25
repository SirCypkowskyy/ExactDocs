import { ChevronsUpDown, ListFilter } from "lucide-react";
import type * as React from "react";
import { trigger as triggerRecipe } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "../button";
import { LibraryMark } from "../library-mark";
import { messages } from "../messages";
import { Tag, TagList } from "../tags";
import type { LibraryOption } from "./options";

/* What opens the list, and the chips of a field that holds several libraries. */

interface TriggerProps extends React.ComponentProps<"button"> {
  id: string;
  chosen: readonly string[];
  /** The single chosen library. */
  shown: LibraryOption | undefined;
}

/** The toolbar trigger: an outline button naming the filter and what it holds. */
export function FilterTrigger({
  id,
  label,
  chosen,
  shown,
  ...rest
}: TriggerProps & { label: string }) {
  const t = useMessages(messages).libraryPicker;
  const value = shown?.id ?? (chosen.length > 0 ? t.selected(chosen.length) : "");
  return (
    <Button
      {...rest}
      id={id}
      variant="outline"
      size="sm"
      aria-label={value ? `${label}: ${value}` : label}
      className={cn("max-w-full", value && "border-muted-foreground/50")}
    >
      <ListFilter aria-hidden="true" data-icon-motion="tilt" />
      {label}
      {value && (
        <span className="flex min-w-0 items-center gap-1.5 border-l border-rule pl-2">
          {shown && <LibraryMark id={shown.id} logo={shown.logo} size="sm" />}
          <span className={cn("max-w-40 truncate", shown && "font-mono text-mono")}>{value}</span>
        </span>
      )}
    </Button>
  );
}

/** A field's trigger: a control-like box with the choice (or the placeholder) and a chevron. */
export function FieldTrigger({
  id,
  labelId,
  chosen,
  shown,
  placeholder,
  ...rest
}: TriggerProps & { labelId: string; placeholder: string | undefined }) {
  const t = useMessages(messages).libraryPicker;
  const fallback = placeholder ?? t.choose;
  const text = shown?.id ?? (chosen.length > 0 ? t.selected(chosen.length) : fallback);
  return (
    <button
      {...rest}
      id={id}
      type="button"
      aria-labelledby={`${labelId} ${id}`}
      className={cn(triggerRecipe, "w-full")}
    >
      <span className="flex min-w-0 items-center gap-2">
        {shown && <LibraryMark id={shown.id} logo={shown.logo} size="sm" />}
        <span
          className={cn(
            "truncate",
            shown && "font-mono text-mono",
            chosen.length === 0 && "text-muted-foreground",
          )}
        >
          {text}
        </span>
      </span>
      <ChevronsUpDown aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
    </button>
  );
}

/** A field's chosen libraries as removable chips. */
export function ChosenTags({
  ids,
  find,
  onChange,
}: {
  ids: readonly string[];
  find: (id: string) => LibraryOption | undefined;
  onChange: (ids: string[]) => void;
}) {
  const t = useMessages(messages).libraryPicker;
  if (ids.length === 0) return null;
  return (
    <TagList label={t.chosen}>
      {ids.map((id) => (
        <li key={id} className="reveal flex min-w-0">
          <Tag
            mono
            leading={<LibraryMark id={id} logo={find(id)?.logo} size="sm" className="size-5" />}
            removeLabel={t.remove(id)}
            onRemove={() => onChange(ids.filter((v) => v !== id))}
            className="pl-1.5"
          >
            {id}
          </Tag>
        </li>
      ))}
    </TagList>
  );
}
