import { Link } from "@tanstack/react-router";
import { LibraryBig, SearchX } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { Button, buttonVariants } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/page";
import { NAMED_LIBRARIES } from "../constants";
import { messages } from "../messages";

/** Nothing to search yet. The Libraries page says how to add one, to whoever may. */
export function NoLibraries() {
  const t = useMessages(messages).results;
  return (
    <EmptyState
      icon={<LibraryBig aria-hidden="true" />}
      title={t.noLibraries}
      action={
        <Link to="/" className={buttonVariants({ variant: "outline" })}>
          <LibraryBig aria-hidden="true" data-icon-motion="pop" />
          {t.toLibraries}
        </Link>
      }
    >
      {t.noLibrariesHint}
    </EmptyState>
  );
}

/** A query that found nothing: what was asked and where, and the wider search if there is one. */
export function NoResults({
  q,
  libraries,
  searched,
  onSearchAll,
}: {
  q: string;
  /** The libraries searched, when there are others; empty when every one was. */
  libraries: readonly string[];
  /** How many libraries there are to search. */
  searched: number;
  onSearchAll: () => void;
}) {
  const t = useMessages(messages).results;
  const some = libraries.length > 0;
  return (
    <EmptyState
      icon={<SearchX aria-hidden="true" />}
      // A query may be 2,000 characters long.
      title={<span className="line-clamp-3">{t.none(q)}</span>}
      action={
        some && (
          <Button variant="outline" size="sm" onClick={onSearchAll}>
            <LibraryBig aria-hidden="true" data-icon-motion="pop" />
            {t.searchAll}
          </Button>
        )
      }
    >
      {some
        ? t.noneIn(
            libraries.length <= NAMED_LIBRARIES ? libraries.join(", ") : t.count(libraries.length),
          )
        : t.noneInAll(searched)}
    </EmptyState>
  );
}
