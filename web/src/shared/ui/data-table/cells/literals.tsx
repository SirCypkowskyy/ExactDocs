import { Copy } from "lucide-react";
import type { ReactNode } from "react";
import { CHIP_LOOKS } from "@/shared/config/data-table";
import { formatNumber, useLanguage, useMessages } from "@/shared/lib/i18n";
import { useFlash } from "@/shared/lib/use-flash";
import { Button, IconButton } from "../../button";
import { messages } from "../../messages";
import { Popover, PopoverContent, PopoverTrigger } from "../../popover";
import { copyText } from "../../states/copy-text";

/* Literals in a cell: one to copy, or a short list of them. */

/**
 * A literal to copy (an ID, a token prefix): mono text and a copy button whose icon turns into a
 * check for a moment; a status line says it was copied.
 */
export function MonoCopy({
  value,
  display,
  what,
}: {
  value: string;
  /** What to show when it differs from what is copied (a shortened ID). */
  display?: string;
  /** What it is, for the button's name: "job ID". */
  what: string;
}) {
  const t = useMessages(messages).dataTable;
  const [done, flash] = useFlash();
  return (
    <span className="inline-flex min-w-0 items-center gap-0.5">
      <span title={value} className="truncate font-mono text-mono">
        {display ?? value}
      </span>
      <IconButton
        label={t.copy(what)}
        size="icon-sm"
        done={done}
        className="-my-2 text-muted-foreground"
        onClick={() => void copyText(value).then((copied) => copied && flash())}
      >
        <Copy aria-hidden="true" data-icon-motion="pop" />
      </IconButton>
      <span role="status" className="sr-only">
        {done ? t.copied(what) : ""}
      </span>
    </span>
  );
}

/**
 * A short list of literals (groups, libraries, tags): the first `shown` as chips, the rest behind
 * a "+N" button that opens all of them in a popover. None is `empty` (a dash).
 */
export function Chips({
  items,
  label,
  more,
  title,
  shown = 2,
  look = "mono",
  empty = "–",
}: {
  items: readonly string[];
  /** The list's accessible name ("Tags"); none leaves it unnamed. */
  label?: string;
  /** The "+N" button's name: "2 more groups of carol". */
  more: (n: number) => string;
  /** The popover's heading: "Groups of carol". */
  title: string;
  /** Chips before "+N". */
  shown?: number;
  /** `mono` chips for IDs and names, neutral `pill`s for tags. */
  look?: keyof typeof CHIP_LOOKS;
  empty?: ReactNode;
}) {
  const language = useLanguage();
  if (items.length === 0) return <span className="text-muted-foreground">{empty}</span>;
  const rest = items.length - shown;
  const chip = CHIP_LOOKS[look];
  return (
    <ul aria-label={label} className="flex flex-wrap items-center gap-1.5">
      {items.slice(0, shown).map((item) => (
        <li key={item} className={chip}>
          {item}
        </li>
      ))}
      {rest > 0 && (
        <li className="flex">
          <Popover>
            <PopoverTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                aria-label={more(rest)}
                className="num -my-2 min-w-11 px-1.5 py-0 text-small text-muted-foreground data-[state=open]:bg-accent fine:min-h-6 fine:min-w-6"
              >
                +{formatNumber(rest, language)}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto max-w-80 p-3">
              <p className="mb-2 text-small text-muted-foreground">{title}</p>
              <ul className="flex flex-wrap gap-1.5">
                {items.map((item) => (
                  <li key={item} className={chip}>
                    {item}
                  </li>
                ))}
              </ul>
            </PopoverContent>
          </Popover>
        </li>
      )}
    </ul>
  );
}
