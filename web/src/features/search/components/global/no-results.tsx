import type { UseQueryResult } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Search, SearchX, X } from "lucide-react";
import { kbd } from "@/shared/config/recipes";
import { HttpError } from "@/shared/lib/http";
import { common, useMessages } from "@/shared/lib/i18n";
import { buttonVariants } from "@/shared/ui/button";
import { EmptyState } from "@/shared/ui/page";
import { messages } from "../../messages";
import type { GlobalResults } from "../../model/global";
import { focusGlobalInput } from "../keyboard";
import { Failed } from "../search-states";

/* What the page says in place of hits: before a query, without an answer, without a match. */

/** Nothing found, or a library that cannot be searched: says why and how to widen. */
export function NoResults({
  q,
  library,
  unavailable = false,
}: {
  q: string;
  library: string | undefined;
  unavailable?: boolean;
}) {
  const t = useMessages(messages);
  const c = useMessages(common);
  return (
    <EmptyState
      icon={<SearchX aria-hidden="true" />}
      headingLevel={2}
      className="max-w-2xl"
      title={
        unavailable
          ? t.empty.unavailableTitle
          : library
            ? t.empty.noResultsIn(library)
            : t.empty.noResults
      }
      action={
        library ? (
          <Link to="/search" search={{ q }} className={buttonVariants({ variant: "outline" })}>
            <Search aria-hidden="true" data-icon-motion="tilt" />
            {t.box.searchAll}
          </Link>
        ) : (
          <Link
            to="/search"
            className={buttonVariants({ variant: "outline" })}
            onClick={focusGlobalInput}
          >
            <X aria-hidden="true" data-icon-motion="turn" />
            {c.clearSearch}
          </Link>
        )
      }
    >
      {unavailable
        ? t.empty.unavailable(
            <span className="font-mono text-foreground [overflow-wrap:anywhere]">{library}</span>,
          )
        : t.empty.nothing(
            <span className="font-medium text-foreground [overflow-wrap:anywhere]">
              {t.results.quote(q)}
            </span>,
            Boolean(library),
          )}
    </EmptyState>
  );
}

export type GlobalQuery = UseQueryResult<GlobalResults>;

/** Before a query: what the box searches and what to type into it. */
export function Prompt() {
  const t = useMessages(messages);
  return (
    <EmptyState icon={<Search aria-hidden="true" />} title={t.prompt.title} className="max-w-2xl">
      {t.prompt.body(
        <span className="font-mono text-foreground">retry policy</span>,
        <span className="font-mono text-foreground">401 unauthorized</span>,
      )}
      <span className="mt-2 hidden lg:block">{t.prompt.slash(<kbd className={kbd}>/</kbd>)}</span>
    </EmptyState>
  );
}

/** A search that failed: a library that is gone gets the way back, anything else its reason. */
export function Unanswered({
  q,
  library,
  result,
}: {
  q: string;
  library?: string;
  result: GlobalQuery;
}) {
  const gone = result.error instanceof HttpError && result.error.status === 404;
  if (gone && library) return <NoResults q={q} library={library} unavailable />;
  return <Failed error={result.error} onRetry={result.refetch} />;
}
