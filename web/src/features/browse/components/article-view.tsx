import { useQuery } from "@tanstack/react-query";
import { type HistoryState, Navigate, useRouterState } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { HttpError } from "@/shared/lib/http";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { VersionStation } from "@/shared/ui/route";
import { Skeleton as Bar } from "@/shared/ui/skeleton";
import { failureReason } from "@/shared/ui/states/failure";
import { OutOfDate, RequestId } from "@/shared/ui/states/load-failed";
import { RetryButton } from "@/shared/ui/states/retry-button";
import { articleQueryOptions, renamedInVersionQueryOptions } from "../api/browse-queries";
import { LARGE_ARTICLE } from "../constants";
import { messages } from "../messages";
import type { Article, LibraryDetail, Version } from "../model/browse";
import { CommitLinks } from "./article/commit-links";
import { NotInVersion } from "./article/not-in-version";
import { PathText } from "./article/path-text";
import type { ArticleViewProps } from "./article/props";
import { RenderedText } from "./article/rendered-text";
import { SourceView } from "./article/source-view";
import { type View, ViewToggle } from "./article/view-toggle";
import { ContentsDisclosure, ContentsRail } from "./contents";
import { TagEditor } from "./tag-editor";

// Same blocks as the loaded article, so the content lands where the placeholder was.
function ArticleSkeleton() {
  return (
    <div aria-hidden="true" className="pending-in max-w-[72ch] space-y-3">
      <Bar className="h-5 w-72 max-w-full" />
      <Bar className="h-9 w-1/2" />
      <Bar className="h-6 w-80 max-w-full" />
      <div className="space-y-2.5 pt-6">
        {["w-11/12", "w-full", "w-4/5", "w-full", "w-2/3"].map((w) => (
          <Bar key={w} className={`h-4 ${w}`} />
        ))}
      </div>
      <Bar className="mt-4 h-40 rounded-lg" />
    </div>
  );
}

function Body({
  article,
  owner,
  repo,
  library,
  version,
  tags,
  movedFrom,
}: {
  article: Article;
  owner: string;
  repo: string;
  library: LibraryDetail;
  version: Version;
  tags: string | undefined;
  /** The path a link asked for, when it led here through a rename. */
  movedFrom: string | undefined;
}) {
  const t = useMessages(messages).article;
  const large = article.content.length > LARGE_ARTICLE;
  const [view, setView] = useState<View>(large ? "source" : "rendered");
  const text = useRef<HTMLElement>(null);
  const contents = {
    article: text,
    owner,
    repo,
    version: version.ref,
    path: article.path,
    tags,
  };
  return (
    <div className="min-w-0 xl:grid xl:grid-cols-[minmax(0,72ch)_13rem] xl:gap-x-12">
      <article className="min-w-0 max-w-[72ch]">
        {movedFrom && (
          <p className="mb-3 text-body text-pretty text-muted-foreground">
            {t.movedFrom(
              <code className="font-mono text-foreground [overflow-wrap:anywhere]">
                <PathText path={movedFrom} />
              </code>,
              version.ref,
            )}
          </p>
        )}
        <header>
          {/* The route: version, path, commit. */}
          <p className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-body text-muted-foreground">
            <VersionStation
              version={version.ref}
              isDefault={version.is_default}
              className="text-foreground"
            />
            <span
              aria-hidden="true"
              className="route-draw h-0.5 w-3 flex-none rounded-full bg-route/50"
            />
            <span className="min-w-0 font-mono text-mono [overflow-wrap:anywhere]">
              <PathText path={article.path} />
            </span>
          </p>
          <h2 className="mt-2 text-reader-title font-semibold tracking-[-0.015em] text-balance [overflow-wrap:anywhere]">
            {article.title}
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
            <CommitLinks library={library} version={version} fileUrl={article.source_url} />
            <div className="ml-auto">
              <ViewToggle view={view} onChange={setView} />
            </div>
          </div>
          <div className="mt-3">
            <TagEditor owner={owner} repo={repo} article={article} />
          </div>
          {view === "rendered" && <ContentsDisclosure {...contents} />}
        </header>
        {view === "rendered" ? (
          <section ref={text} aria-label={t.articleText} className="mt-8 border-t border-rule pt-6">
            <RenderedText
              article={article}
              owner={owner}
              repo={repo}
              library={library}
              version={version}
              tags={tags}
              onSource={() => setView("source")}
            />
          </section>
        ) : (
          <SourceView text={article.content} large={large} onRender={() => setView("rendered")} />
        )}
      </article>
      {view === "rendered" && (
        <aside aria-label={t.contents} className="hidden xl:block">
          <ContentsRail {...contents} />
        </aside>
      )}
    </div>
  );
}

/**
 * The article pane: loading, the text, "not in this version" with suggestions, or an error.
 * A path the version does not have is first looked up in the version's renames: a link to an
 * article git saw moved opens its new path instead, in the same version and at the same anchor.
 */
export function ArticleView(props: ArticleViewProps) {
  const { owner, repo, version, path, tags } = props;
  const t = useMessages(messages).article;
  const language = useLanguage();
  const at = { owner, repo, ref: version.ref, sha: version.commit_sha };
  const query = useQuery(articleQueryOptions(at, path));
  // An article that has loaded stays on screen when a refresh fails, a 404 included.
  const failure = query.isLoadingError ? query.error : undefined;
  const missing = failure instanceof HttpError && failure.status === 404;
  const renamed = useQuery({ ...renamedInVersionQueryOptions(at, path), enabled: missing });
  // Set by the redirect below; any other navigation drops it.
  const movedFrom = useRouterState({
    select: (s) => {
      const from = (s.location.state as { movedFrom?: unknown }).movedFrom;
      return typeof from === "string" && from !== path ? from : undefined;
    },
  });
  if (missing && renamed.data) {
    return (
      <Navigate
        to="/libraries/$owner/$repo"
        params={{ owner, repo }}
        search={{ version: version.ref, path: renamed.data, tags }}
        hash={true}
        state={{ movedFrom: path } as HistoryState}
        replace
      />
    );
  }
  if (query.isPending || (missing && renamed.isPending)) {
    return (
      <div role="status" aria-busy="true">
        <span className="sr-only">{t.loading(path)}</span>
        <ArticleSkeleton />
      </div>
    );
  }
  if (missing) return <NotInVersion {...props} suggestions={failure.closeMatches} />;
  if (query.isLoadingError) {
    return (
      <div role="alert" className="max-w-[72ch]">
        <h2 className="text-title font-semibold">{t.loadFailed}</h2>
        <p className="mt-2 mb-4 text-body text-muted-foreground [overflow-wrap:anywhere]">
          {failureReason(query.error, language)} <RequestId error={query.error} />
        </p>
        <RetryButton onRetry={query.refetch} />
      </div>
    );
  }
  return (
    <>
      <OutOfDate query={query} />
      <Body {...props} article={query.data} movedFrom={movedFrom} />
    </>
  );
}
