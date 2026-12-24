import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useId } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { normalizeQuery } from "@/shared/lib/search-query";
import { cn } from "@/shared/lib/utils";
import { Page, PageHeader } from "@/shared/ui/page";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import { globalSearchQueryOptions } from "../api/global-search-queries";
import { GLOBAL_RESULTS_ID } from "../constants";
import { searchHelp } from "../help";
import { messages } from "../messages";
import { statusLine } from "../model/global";
import { Facets } from "./global/facets";
import { type GlobalQuery, NoResults, Prompt, Unanswered } from "./global/no-results";
import { Results } from "./global/results";
import { GlobalSearchBox } from "./global-search-box";
import { Skeleton } from "./hit-parts";
import { NoLibraries } from "./search-states";

interface BodyProps {
  q: string | undefined;
  library: string | undefined;
  result: GlobalQuery;
}

/** What sits under the box: the prompt, the skeleton, the error, the empty state or the hits. */
function Body({ q, library, result }: BodyProps) {
  const data = result.data;
  const stale = result.isPlaceholderData;

  if (q === undefined) return <Prompt />;
  // Results that have loaded stay when a refresh of them fails.
  if (result.isLoadingError)
    return <Unanswered q={q} result={result} {...(library && { library })} />;
  const hits = data !== undefined && data.results.length > 0;
  // "No results" of the last query is no answer to this one.
  if (!data || (stale && !hits)) return <Skeleton chips />;
  if (!library && data.libraries_searched + data.libraries_omitted === 0) return <NoLibraries />;

  return (
    <div className="grid gap-6 lg:grid-cols-[15rem_minmax(0,1fr)] lg:items-start lg:gap-10">
      {data.libraries.length > 0 && (
        <div className="lg:sticky lg:top-20">
          <Facets data={data} q={q} {...(library && { library })} />
        </div>
      )}
      <div className={cn("min-w-0 max-w-[72ch]", data.libraries.length === 0 && "lg:col-span-2")}>
        {hits ? (
          <Results data={data} library={library} stale={stale} />
        ) : (
          <NoResults q={q} library={library} />
        )}
      </div>
    </div>
  );
}

/** Results of the global search: hits from every library, grouped per library, with counts. */
export function GlobalSearchPage({ q: raw, library }: { q: string | undefined; library?: string }) {
  const t = useMessages(messages);
  const language = useLanguage();
  const heading = useId();
  const q = normalizeQuery(raw);
  const result = useQuery({
    ...globalSearchQueryOptions({ q: q ?? "", library }),
    enabled: q !== undefined,
  });

  const data = result.data;
  const settled = data !== undefined && !result.isPlaceholderData;
  return (
    <Page>
      <PageHeader
        icon={<Search />}
        help={searchHelp}
        title={
          q ? t.page.title(<span className="[overflow-wrap:anywhere]">{q}</span>) : t.box.searchAll
        }
        description={t.page.description}
      />
      {/* The band's box steps aside on this page (the CSS in GlobalSearchBox): this is the one field.
          Focused while there is no query (Back from an article must not bring the keyboard up). */}
      <div data-tour="search-box" className="mb-8">
        <GlobalSearchBox place="page" prominent autoFocus={q === undefined} />
      </div>
      <section
        id={GLOBAL_RESULTS_ID}
        data-tour="search-results"
        aria-labelledby={heading}
        aria-busy={result.isFetching}
        className="min-w-0"
      >
        <h2 id={heading} className="sr-only">
          {t.results.heading}
        </h2>
        <p role="status" className="sr-only">
          {settled && q
            ? statusLine(data.results.length, q, library, data.coverage.complete, language)
            : ""}
        </p>
        <OutOfDate query={result} />
        <Body q={q} library={library} result={result} />
      </section>
    </Page>
  );
}
