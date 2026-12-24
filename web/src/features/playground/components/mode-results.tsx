import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { HttpError } from "@/shared/lib/http";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { RetrievalLine } from "@/shared/ui/retrieval-line";
import { failureReason } from "@/shared/ui/states/failure";
import { RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";
import { playgroundSearchQueryOptions } from "../api/playground-queries";
import { MODE_ICONS, resultCard, resultList } from "../constants";
import { messages } from "../messages";
import {
  fallbackSentence,
  librariesRanked,
  type PlaygroundHit,
  type PlaygroundMode,
  rankLabels,
} from "../model/playground";
import { NoLibraries, NoResults } from "./no-results";
import { Notice, ResultHead, ResultsHeading, ResultsSkeleton } from "./parts";

function Hit({ hit, place }: { hit: PlaygroundHit; place: number }) {
  const t = useMessages(messages);
  const language = useLanguage();
  return (
    <li className={cn(resultCard, "row-in")}>
      <ResultHead
        library={hit.library}
        version={hit.version}
        articlePath={hit.article_path}
        anchor={hit.anchor}
        headingPath={hit.heading_path}
      />
      <p className="mt-2 text-body whitespace-pre-wrap [overflow-wrap:anywhere]">{hit.snippet}</p>
      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-small text-muted-foreground">
        <span className="font-medium text-foreground tabular-nums">{place}.</span>
        <span className="tabular-nums" title={t.results.scoreTitle}>
          {t.results.score(hit.score)}
        </span>
        {rankLabels(hit, language).map((label) => (
          <Badge key={label} className="font-mono">
            {label}
          </Badge>
        ))}
      </div>
    </li>
  );
}

/** One mode's results for the playground's query: what answered, why, and each result's ranks. */
export function ModeResults({
  q,
  mode,
  libraries,
  onSearchAll,
}: {
  q: string;
  mode: PlaygroundMode;
  libraries: readonly string[];
  /** Runs the same query over every library, from a search of a few that found nothing. */
  onSearchAll: () => void;
}) {
  const t = useMessages(messages);
  const language = useLanguage();
  const headingId = useId();
  const { data, error, isLoadingError, isFetching, refetch } = useQuery(
    playgroundSearchQueryOptions(q, mode, libraries),
  );
  const ranked = data ? librariesRanked(libraries, data) : 0;
  return (
    <section aria-labelledby={headingId} aria-busy={isFetching} className="min-w-0 space-y-3">
      <ResultsHeading id={headingId} icon={MODE_ICONS[mode]}>
        {t.modes[mode]}
      </ResultsHeading>
      {isLoadingError && (
        <Notice tone="error" action={<RetryButton onRetry={refetch} />}>
          {error instanceof HttpError && error.code === "mode_unavailable"
            ? t.results.unavailable(error.message)
            : `${t.results.failed} ${failureReason(error, language)}`}
          <RequestId error={error} />
        </Notice>
      )}
      {!isLoadingError && !data && (
        <>
          <p role="status" className="text-body text-muted-foreground">
            {t.results.searching}
          </p>
          <ResultsSkeleton />
        </>
      )}
      {data?.libraries_searched === 0 && <NoLibraries />}
      {data && data.libraries_searched > 0 && (
        <>
          <p className="text-body text-muted-foreground">
            {t.results.answeredBy(
              <span className="font-medium text-foreground">{data.retrieval.mode}</span>,
              data.results.length,
              ranked,
            )}
          </p>
          <RetrievalLine retrieval={data.retrieval} />
          {data.retrieval.fallback_reason && (
            <Notice tone="note">
              {fallbackSentence(data.retrieval.fallback_reason, language)}{" "}
              <span className="font-mono text-mono">({data.retrieval.fallback_reason})</span>
            </Notice>
          )}
          {data.libraries_without_vectors.length > 0 && (
            <p className="text-body text-muted-foreground [overflow-wrap:anywhere]">
              {t.results.withoutVectors(data.libraries_without_vectors.join(", "))}
            </p>
          )}
          {data.results.length === 0 ? (
            <NoResults
              q={q}
              libraries={ranked < data.libraries_searched ? libraries : []}
              searched={data.libraries_searched}
              onSearchAll={onSearchAll}
            />
          ) : (
            <ol aria-label={t.results.list(t.modes[mode])} className={resultList}>
              {data.results.map((hit, i) => (
                <Hit key={`${hit.library}:${hit.chunk_id}`} hit={hit} place={i + 1} />
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}
