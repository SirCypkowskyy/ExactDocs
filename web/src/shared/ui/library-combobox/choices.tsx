import { CircleAlert, Plus, RefreshCw } from "lucide-react";
import { type ReactNode, useCallback, useState } from "react";
import { common, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "../button";
import {
  Command,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "../command";
import { messages } from "../messages";
import { Skeleton } from "../skeleton";
import { type Arranged, activeOf } from "./arrange";
import { OptionRow } from "./option-row";
import type { LibraryOption } from "./options";
import type { Source } from "./source";

/* The popover's content: the text box, the live line, the states and the list. */

/**
 * cmdk names the highlighted row in `aria-activedescendant` only once the highlight moves; until
 * then a screen reader would hear nothing on opening. This ref points the input at the highlighted
 * row whenever it changes.
 */
function useActiveDescendant() {
  return useCallback((node: HTMLDivElement | null) => {
    if (!node) return;
    const sync = () => {
      const input = node.querySelector("[cmdk-input]");
      const row = node.querySelector('[cmdk-item][aria-selected="true"]');
      if (!input) return;
      if (row?.id) {
        if (input.getAttribute("aria-activedescendant") !== row.id) {
          input.setAttribute("aria-activedescendant", row.id);
        }
      } else if (input.hasAttribute("aria-activedescendant")) {
        input.removeAttribute("aria-activedescendant");
      }
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(node, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ["aria-selected"],
    });
    return () => observer.disconnect();
  }, []);
}

/** What the live line says: loading, failed, nothing, or how many match. */
function useAnnouncement(source: Source, rows: Arranged, typed: string): string {
  const t = useMessages(messages).libraryPicker;
  if (source.status === "pending") return t.loading;
  if (source.status === "error") return t.failed;
  const count = source.all.length + rows.extra.length + (rows.typedChoice ? 1 : 0);
  if (count > 0) return t.found(count);
  return typed ? t.noMatch(typed) : t.none;
}

/** Loading (skeleton rows) and failed (a sentence and Try again) in place of the list. */
function ListStates({ source }: { source: Source }) {
  const t = useMessages(messages).libraryPicker;
  const c = useMessages(common);
  if (source.status === "pending") {
    return (
      <div aria-hidden="true" className="space-y-1 p-2">
        {["w-40", "w-32", "w-44"].map((w) => (
          <div key={w} className="flex h-11 items-center gap-2.5 px-2 fine:h-8">
            <Skeleton className="size-6 rounded-md" />
            <Skeleton className={cn("h-3.5", w)} />
          </div>
        ))}
      </div>
    );
  }
  if (source.status === "error") {
    return (
      <div role="alert" className="flex flex-col items-start gap-2 p-3 text-body">
        <p className="flex items-center gap-2 text-destructive-ink">
          <CircleAlert aria-hidden="true" data-icon-motion="alert" className="size-4" />
          {t.failed}
        </p>
        <Button variant="outline" size="sm" onClick={source.retry}>
          <RefreshCw aria-hidden="true" data-icon-motion="refresh" />
          {c.retry}
        </Button>
      </div>
    );
  }
  return null;
}

/** The typed value offered as itself ("Use /gone/lib"). */
function TypedChoice({ id, onChoose }: { id: string; onChoose: (option: LibraryOption) => void }) {
  const t = useMessages(messages).libraryPicker;
  return (
    <CommandGroup>
      <CommandItem value={`custom ${id}`} onSelect={() => onChoose({ id })} className="gap-2.5">
        <Plus aria-hidden="true" data-icon-motion="turn" />
        <span className="min-w-0 truncate">
          {t.typedChoice(<span className="font-mono text-mono">{id}</span>)}
        </span>
      </CommandItem>
    </CommandGroup>
  );
}

/** The rows in their groups: the typed value, Recent, chosen elsewhere, then the libraries. */
function ChoiceGroups({
  rows,
  row,
  onChoose,
}: {
  rows: Arranged;
  row: (option: LibraryOption, key: string) => ReactNode;
  onChoose: (option: LibraryOption) => void;
}) {
  const t = useMessages(messages).libraryPicker;
  const recent = rows.recents.length > 0;
  return (
    <>
      {rows.typedChoice && <TypedChoice id={rows.typedChoice} onChoose={onChoose} />}
      {recent && (
        <CommandGroup heading={t.recent}>
          {rows.recents.map((option) => row(option, `recent ${option.id}`))}
        </CommandGroup>
      )}
      {rows.extra.length > 0 && (
        <CommandGroup>{rows.extra.map((option) => row(option, `extra ${option.id}`))}</CommandGroup>
      )}
      {rows.groups.map(([owner, items]) => (
        <CommandGroup key={owner ?? ""} heading={owner ?? (recent ? t.all : undefined)}>
          {items.map((option) => row(option, option.id))}
        </CommandGroup>
      ))}
    </>
  );
}

/** Under a list the API cut short: how much is shown, and to type to narrow it. */
function PartialNote({ source }: { source: Source }) {
  const t = useMessages(messages).libraryPicker;
  if (source.status !== "ready" || (source.total ?? 0) <= source.all.length) return null;
  return (
    <p className="border-t border-rule px-3 py-2 text-small text-muted-foreground">
      {t.partial(source.all.length, source.total ?? 0)}
    </p>
  );
}

/** Nothing to list: no library matches the text, or there are none. */
function NothingListed({ typed }: { typed: string }) {
  const t = useMessages(messages).libraryPicker;
  return (
    <p role="presentation" className="px-2 py-6 text-center text-body text-muted-foreground">
      {typed ? t.noMatch(typed) : t.none}
    </p>
  );
}

/** Clear at the list's end, while something is chosen. */
function ClearRow({ onClear }: { onClear: () => void }) {
  const t = useMessages(messages).libraryPicker;
  return (
    <>
      <CommandSeparator />
      <CommandGroup>
        <CommandItem value="__clear__" onSelect={onClear} className="justify-center">
          {t.clear}
        </CommandItem>
      </CommandGroup>
    </>
  );
}

interface ChoicesProps {
  label: string;
  multiple: boolean;
  open: boolean;
  source: Source;
  rows: Arranged;
  chosen: readonly string[];
  single: string | undefined;
  text: string;
  onText: (text: string) => void;
  onChoose: (option: LibraryOption) => void;
  onClear: () => void;
}

/** The popover's content: the text box, the live line, the states and the list. */
export function Choices({
  label,
  multiple,
  open,
  source,
  rows,
  chosen,
  single,
  text,
  onText,
  onChoose,
  onClear,
}: ChoicesProps) {
  const t = useMessages(messages).libraryPicker;
  const root = useActiveDescendant();
  const [active, setActive] = useState("");
  const typed = text.trim();
  const announce = useAnnouncement(source, rows, typed);
  const picked = new Set(chosen);
  const row = (option: LibraryOption, key: string) => (
    <OptionRow
      key={key}
      value={key}
      option={option}
      on={picked.has(option.id)}
      multiple={multiple}
      onSelect={() => onChoose(option)}
    />
  );
  return (
    // cmdk names its input with a hidden label of its own (`aria-labelledby`), from `label`.
    <Command
      ref={root}
      shouldFilter={false}
      label={t.find}
      value={activeOf(rows.keys, active, single)}
      onValueChange={setActive}
    >
      <CommandInput value={text} onValueChange={onText} placeholder={t.findPlaceholder} />
      <p role="status" className="sr-only">
        {open ? announce : ""}
      </p>
      <ListStates source={source} />
      {source.status === "ready" && (
        <CommandList
          label={label}
          aria-multiselectable={multiple || undefined}
          aria-busy={source.fetching || undefined}
        >
          <ChoiceGroups rows={rows} row={row} onChoose={onChoose} />
          {rows.keys.length === 0 && <NothingListed typed={typed} />}
          {chosen.length > 0 && <ClearRow onClear={onClear} />}
        </CommandList>
      )}
      <PartialNote source={source} />
    </Command>
  );
}
