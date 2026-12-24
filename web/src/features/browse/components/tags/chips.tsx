import { X } from "lucide-react";
import type { ReactNode } from "react";
import { pill, pillTone } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { IconButton } from "@/shared/ui/button";
import { messages } from "../../messages";
import type { ManualTag } from "../../model/article-tags";

/* An article's tags as they show: a labelled group, plain tags, and one set by hand. */

export function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
      <dt className="text-small text-muted-foreground">{label}</dt>
      <dd className="m-0 min-w-0">{children}</dd>
    </div>
  );
}

export function Plain({ tags, label }: { tags: readonly string[]; label: string }) {
  return (
    <ul aria-label={label} className="flex flex-wrap gap-1.5">
      {tags.map((t) => (
        <li key={t} className={cn(pill, "h-6", pillTone.neutral, "text-foreground")}>
          {t}
        </li>
      ))}
    </ul>
  );
}

/** One manual tag, where it was set when that is an older path, and its remove button. */
export function ManualChip({
  tag,
  inherited,
  busy,
  buttonRef,
  onRemove,
}: {
  tag: ManualTag;
  inherited: boolean;
  busy: boolean;
  buttonRef: (button: HTMLButtonElement | null) => void;
  onRemove: () => void;
}) {
  const t = useMessages(messages).tags;
  return (
    <li className="row-in inline-flex items-center gap-0.5 rounded-full bg-route-soft pl-2.5 text-small font-medium">
      <span>{tag.tag}</span>
      {inherited && (
        <span className="ml-1 font-normal text-muted-foreground [overflow-wrap:anywhere]">
          {t.setOn(<span className="font-mono">{tag.path}</span>)}
        </span>
      )}
      <IconButton
        ref={buttonRef}
        label={inherited ? t.removeTagSetOn(tag.tag, tag.path) : t.removeTag(tag.tag)}
        size="icon-sm"
        motion="turn"
        // Not `disabled`: that would drop the focus while the change is saved.
        aria-disabled={busy || undefined}
        onClick={onRemove}
        className="rounded-full text-muted-foreground hover:bg-background/70 fine:size-6 [&_svg]:size-3.5"
      >
        <X aria-hidden="true" />
      </IconButton>
    </li>
  );
}
