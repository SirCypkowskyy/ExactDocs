import { Link } from "@tanstack/react-router";
import { kbd } from "@/shared/config/recipes";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { LibraryMark } from "@/shared/ui/library-mark";
import { RetrievalLine } from "@/shared/ui/retrieval-line";
import { Commit } from "@/shared/ui/route";
import { messages } from "../../messages";
import {
  countLine,
  type GlobalHit,
  type GlobalResults,
  splitLibrary,
  totalMatches,
} from "../../model/global";
import { Crumbs, Snippet } from "../hit-parts";
import { focusGlobalInput, onArrows } from "../keyboard";

/* The hits of a search over every library, grouped by library. */

interface Group {
  library: string;
  version: string;
  commit: string;
  hits: GlobalHit[];
}

/** Hits per library, in the order each library first appears (best hit first). */
function groupByLibrary(hits: readonly GlobalHit[]): Group[] {
  const groups = new Map<string, Group>();
  for (const hit of hits) {
    const key = `${hit.library}@${hit.version}`;
    const group = groups.get(key);
    if (group) group.hits.push(hit);
    else
      groups.set(key, {
        library: hit.library,
        version: hit.version,
        commit: hit.commit_sha,
        hits: [hit],
      });
  }
  return [...groups.values()];
}

function Hit({ hit }: { hit: GlobalHit }) {
  const { owner, repo } = splitLibrary(hit.library);
  return (
    // The whole row is the target (the title link stretches over it).
    <li className="row-in relative rounded-lg px-3 py-4 transition-colors duration-(--dur-fast) can-hover:hover:bg-raised">
      <Link
        data-result=""
        to="/libraries/$owner/$repo"
        params={{ owner, repo }}
        search={{ version: hit.version, path: hit.article_path }}
        {...(hit.anchor ? { hash: hit.anchor } : {})}
        className="rounded-md outline-none after:absolute after:inset-0 after:rounded-md after:content-[''] focus-visible:after:ring-2 focus-visible:after:ring-ring"
      >
        <Crumbs hit={hit} />
        <span className="mt-0.5 block font-mono text-small text-muted-foreground [overflow-wrap:anywhere]">
          {hit.article_path}
        </span>
      </Link>
      <Snippet hit={hit} />
    </li>
  );
}

/** One library's hits under its route: library, version, commit. */
function HitGroup({ group }: { group: Group }) {
  const t = useMessages(messages);
  const { owner, repo } = splitLibrary(group.library);
  return (
    <li>
      <h2 className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-body font-medium">
        <LibraryMark id={group.library} size="sm" />
        <Link
          to="/libraries/$owner/$repo"
          params={{ owner, repo }}
          search={{ version: group.version }}
          className="min-w-0 truncate rounded-sm outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          {owner}/{repo}
        </Link>
        <span
          aria-hidden="true"
          className="route-draw h-0.5 w-4 flex-none rounded-full bg-route/60"
        />
        <span className="min-w-0 font-mono text-small [overflow-wrap:anywhere]">
          <span className="sr-only">{t.results.version}</span>
          {group.version}
        </span>
        <span
          aria-hidden="true"
          className="route-draw h-0.5 w-4 flex-none rounded-full bg-route/60"
        />
        <span>
          <span className="sr-only">{t.results.commit}</span>
          <Commit sha={group.commit} />
        </span>
      </h2>
      <ul className="-mx-3 mt-2 divide-y divide-rule">
        {group.hits.map((hit) => (
          <Hit key={`${hit.library}:${hit.chunk_id}`} hit={hit} />
        ))}
      </ul>
    </li>
  );
}

function Notes({ data, library }: { data: GlobalResults; library: string | undefined }) {
  const t = useMessages(messages);
  const all = data.libraries_searched + data.libraries_omitted;
  return (
    <>
      {!data.coverage.complete && (
        <p className="mt-6 text-body text-muted-foreground">
          {t.results.bestOfAll(data.results.length, Boolean(library))}
        </p>
      )}
      {data.libraries_omitted > 0 && (
        <p className="mt-2 text-body text-muted-foreground">
          {t.results.omitted(
            data.libraries_searched,
            all,
            data.libraries_omitted,
            <Link to="/" className="underline underline-offset-2 hover:text-foreground">
              {t.results.browseLink}
            </Link>,
          )}
        </p>
      )}
      <RetrievalLine retrieval={data.retrieval} className="mt-4" />
    </>
  );
}

export function Results({
  data,
  library,
  stale,
}: {
  data: GlobalResults;
  library: string | undefined;
  stale: boolean;
}) {
  const t = useMessages(messages);
  const language = useLanguage();
  const groups = groupByLibrary(data.results);
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: arrow keys move between the links inside
    <div onKeyDown={onArrows(focusGlobalInput)}>
      <p aria-hidden="true" className="mb-4 flex h-5 items-center text-body text-muted-foreground">
        <span className="font-medium text-foreground">
          {countLine(
            data.results.length,
            totalMatches(data, library),
            data.coverage.complete,
            language,
          )}
        </span>
        &nbsp;{t.results.inLibraries(groups.length)}
        <span className="ml-3 hidden text-small lg:inline">
          {t.results.moveHint(<kbd className={kbd}>↓</kbd>)}
        </span>
      </p>
      <ol
        className={cn(
          "space-y-8 transition-opacity duration-(--dur)",
          stale && "refreshing delay-150",
        )}
      >
        {groups.map((group) => (
          <HitGroup key={`${group.library}@${group.version}`} group={group} />
        ))}
      </ol>
      <Notes data={data} library={library} />
    </div>
  );
}
