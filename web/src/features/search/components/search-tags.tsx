import { useQuery } from "@tanstack/react-query";
import { useMessages } from "@/shared/lib/i18n";
import { tagsQueryOptions } from "@/shared/lib/tags-query";
import { cn } from "@/shared/lib/utils";
import { TagChips } from "@/shared/ui/tag-chips";
import { matchModeButton } from "../constants";
import { messages } from "../messages";
import type { SearchContext } from "../model/context";
import type { TagMatch } from "../model/search";

interface SearchTagsProps {
  ctx: SearchContext;
  onTags: (tags: string | undefined) => void;
  onMatch: (match: TagMatch) => void;
  tagCount: number;
}

/** The tag filter of a search: the shared chips plus "Match any / Match all" once two tags are chosen. */
export function SearchTags({ ctx, onTags, onMatch, tagCount }: SearchTagsProps) {
  const t = useMessages(messages);
  const counted = useQuery(tagsQueryOptions(ctx));
  return (
    <TagChips
      facets={counted.data?.tags ?? []}
      value={ctx.tags}
      loading={counted.isPending}
      failed={counted.isLoadingError}
      onRetry={counted.refetch}
      truncated={counted.data?.truncated ?? false}
      onChange={onTags}
      fixedRow
      trailing={
        tagCount > 1 && (
          <fieldset className="flex min-w-0 overflow-hidden rounded-md ring-1 ring-inset ring-border">
            <legend className="sr-only">{t.tags.mustMatch}</legend>
            {(["any", "all"] as const).map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={ctx.match === m}
                onClick={() => onMatch(m)}
                className={cn(
                  matchModeButton,
                  ctx.match === m
                    ? "bg-route text-primary-foreground"
                    : "bg-secondary text-secondary-foreground can-hover:hover:bg-accent",
                )}
              >
                {m === "any" ? t.tags.matchAny : t.tags.matchAll}
              </button>
            ))}
          </fieldset>
        )
      }
    />
  );
}
