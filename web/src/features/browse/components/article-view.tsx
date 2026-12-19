import { useQuery } from "@tanstack/react-query";
import { type HistoryState, Link, Navigate, useRouterState } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  Code,
  Eye,
  RotateCcw,
} from "lucide-react";
import { Component, Fragment, lazy, type ReactNode, Suspense, useRef, useState } from "react";
import { trigger } from "@/shared/config/recipes";
import { HttpError } from "@/shared/lib/http";
import { common, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button, buttonVariants } from "@/shared/ui/button";
import { VersionStation } from "@/shared/ui/route";
import { Skeleton as Bar } from "@/shared/ui/skeleton";
import {
  accessQueryOptions,
  articleQueryOptions,
  renamedInVersionQueryOptions,
} from "../api/browse-queries";
import { messages } from "../messages";
import {
  type Article,
  commitUrl,
  hostName,
  type LibraryDetail,
  safeHref,
  shortSha,
  type Version,
} from "../model/browse";
import { CopyButton } from "../render/copy-button";
import { assetUrl, blobUrl, rawUrl } from "../render/urls";
import { ContentsDisclosure, ContentsRail } from "./contents";
import { TagEditor } from "./tag-editor";

// The renderer (Markdown parser and all) is its own chunk: the tree and the overview do not wait for it.
const loadMarkdown = () =>
  lazy(() => import("../render/markdown").then((m) => ({ default: m.Markdown })));

/** Past this many characters an article opens as source: parsing it would stall the tab. */
const LARGE = 400_000;

interface ArticleViewProps {
  owner: string;
  repo: string;
  library: LibraryDetail;
  version: Version;
  path: string;
  tags: string | undefined;
}

/** A proof link: one underline under the whole label, so "Commit" and the SHA read as one. */
const external =
  "group inline-flex min-h-11 items-center gap-1 rounded-md px-1 text-body font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring lg:min-h-7";
const underline =
  "underline decoration-route/40 underline-offset-4 transition-[text-decoration-color] duration-(--dur-fast) group-hover:decoration-route group-focus-visible:decoration-route";
const secondary = buttonVariants({ variant: "outline" });

/** A repository path, allowed to break after each slash instead of in the middle of a word. */
function PathText({ path }: { path: string }) {
  return path.split("/").map((part, i, all) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: the same segment can repeat in a path
    <Fragment key={i}>
      {part}
      {i < all.length - 1 && (
        <>
          /<wbr />
        </>
      )}
    </Fragment>
  ));
}

/** Where the exact commit lives: the file at the commit, and the commit itself. */
export function CommitLinks({
  library,
  version,
  fileUrl,
}: {
  library: LibraryDetail;
  version: Version;
  fileUrl?: string | null | undefined;
}) {
  const t = useMessages(messages).article;
  const host = hostName(library.host);
  const file = safeHref(fileUrl);
  const commit = commitUrl(library.host, library.source_url, version.commit_sha);
  return (
    <div className="-ml-1 flex flex-wrap items-center gap-x-4 gap-y-0">
      {file && (
        <a href={file} target="_blank" rel="noopener noreferrer" className={external}>
          <span className={underline}>{t.viewFileOn(host)}</span>
          <ArrowUpRight aria-hidden="true" data-icon-motion="out" className="size-3.5" />
          <span className="sr-only">{t.atCommit(shortSha(version.commit_sha))}</span>
        </a>
      )}
      {commit ? (
        <a href={commit} target="_blank" rel="noopener noreferrer" className={external}>
          <span className={underline}>
            {t.commit} <code className="font-mono">{shortSha(version.commit_sha)}</code>
          </span>
          <ArrowUpRight aria-hidden="true" data-icon-motion="out" className="size-3.5" />
          <span className="sr-only">{t.opensNewTab}</span>
        </a>
      ) : (
        // A host ExactDocs has no link pattern for: the commit, without a link.
        <p className="px-1 text-body text-muted-foreground" title={version.commit_sha}>
          {t.commit}{" "}
          <code className="font-mono text-foreground">{shortSha(version.commit_sha)}</code>
        </p>
      )}
    </div>
  );
}

// Same blocks as the loaded article, so the content lands where the placeholder was.
function ArticleSkeleton() {
  return (
    <div aria-hidden="true" className="max-w-[72ch] space-y-3">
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

function NotInVersion({
  owner,
  repo,
  library,
  version,
  path,
  tags,
  suggestions,
}: ArticleViewProps & { suggestions: readonly string[] }) {
  const t = useMessages(messages).article;
  const newest = library.default_version;
  // A link to a file the import left out: the host has it at this commit.
  const onHost = blobUrl(library.host, library.source_url, version.commit_sha, path);
  const link = cn(trigger, "font-mono");
  return (
    <div className="fade-in max-w-[72ch]">
      <h2 className="text-title font-semibold">
        {t.notIn(<span className="font-mono">{version.ref}</span>)}
      </h2>
      <p className="mt-2 text-body text-pretty text-muted-foreground">
        {t.hasNo(
          version.ref,
          <code className="font-mono text-body text-foreground [overflow-wrap:anywhere]">
            <PathText path={path} />
          </code>,
        )}
      </p>
      {suggestions.length > 0 && (
        <div className="mt-6">
          <h3 className="text-body font-medium">{t.closeMatches(version.ref)}</h3>
          <ul className="mt-2 space-y-1.5">
            {suggestions.map((s) => (
              <li key={s}>
                <Link
                  to="/libraries/$owner/$repo"
                  params={{ owner, repo }}
                  search={{ version: version.ref, path: s, tags }}
                  className={link}
                >
                  <span className="min-w-0 [overflow-wrap:anywhere]">
                    <PathText path={s} />
                  </span>
                  <ChevronRight
                    aria-hidden="true"
                    data-icon-motion="forward"
                    className="size-4 shrink-0 text-muted-foreground"
                  />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-6 flex flex-wrap gap-2">
        <Link
          to="/libraries/$owner/$repo"
          params={{ owner, repo }}
          search={{ version: version.ref, tags }}
          className={secondary}
        >
          <ArrowLeft aria-hidden="true" data-icon-motion="back" />
          {t.showRoot(version.ref)}
        </Link>
        {newest && newest !== version.ref && (
          <Link
            to="/libraries/$owner/$repo"
            params={{ owner, repo }}
            search={{ version: newest, path, tags }}
            className={secondary}
          >
            <ArrowRight aria-hidden="true" data-icon-motion="forward" />
            {t.openPathIn(newest)}
          </Link>
        )}
        {onHost && (
          <a href={onHost} target="_blank" rel="noopener noreferrer" className={secondary}>
            {t.viewOn(hostName(library.host))}
            <ArrowUpRight aria-hidden="true" data-icon-motion="out" />
            <span className="sr-only"> {t.atCommit(shortSha(version.commit_sha))}</span>
          </a>
        )}
      </div>
    </div>
  );
}

const toggle =
  "inline-flex h-11 min-w-20 items-center justify-center gap-1.5 rounded-[5px] px-3 text-body font-medium outline-none transition-[background-color,color,scale] duration-(--dur-fast) ease-(--ease-out) motion-safe:active:scale-[0.97] focus-visible:ring-2 focus-visible:ring-ring lg:h-7";

type View = "rendered" | "source";

/** Rendered text or the file as stored: the source is always one click away. */
function ViewToggle({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  const t = useMessages(messages).article;
  return (
    <fieldset className="m-0 inline-flex min-w-0 rounded-md border-0 bg-secondary p-0.5">
      <legend className="sr-only">{t.view}</legend>
      {(["rendered", "source"] as const).map((v) => (
        <button
          key={v}
          type="button"
          aria-pressed={view === v}
          onClick={() => onChange(v)}
          className={`${toggle} cursor-pointer ${
            view === v
              ? "bg-background text-foreground shadow-xs ring-1 ring-border"
              : "text-muted-foreground can-hover:hover:text-foreground"
          }`}
        >
          {v === "rendered" ? (
            <Eye aria-hidden="true" data-icon-motion="pop" className="size-4" />
          ) : (
            <Code aria-hidden="true" data-icon-motion="pop" className="size-4" />
          )}
          {t[v]}
        </button>
      ))}
    </fieldset>
  );
}

/** Placeholder lines for the renderer's chunk; the article shell is already on screen. */
function TextSkeleton() {
  return (
    <div aria-hidden="true" className="space-y-3">
      {["w-11/12", "w-full", "w-4/5", "w-2/3"].map((w) => (
        <Bar key={w} className={`h-4 ${w}`} />
      ))}
    </div>
  );
}

/** Catches a renderer chunk that failed to load, so the library page around it stays. */
class RenderBoundary extends Component<
  { fallback: (retry: () => void) => ReactNode; children: ReactNode },
  { failed: boolean }
> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  retry = () => this.setState({ failed: false });
  override render() {
    return this.state.failed ? this.props.fallback(this.retry) : this.props.children;
  }
}

function RenderedText({
  article,
  owner,
  repo,
  library,
  version,
  tags,
  onSource,
}: {
  article: Article;
  owner: string;
  repo: string;
  library: LibraryDetail;
  version: Version;
  tags: string | undefined;
  onSource: () => void;
}) {
  const t = useMessages(messages).article;
  const c = useMessages(common);
  const access = useQuery(accessQueryOptions(owner, repo));
  const hash = useRouterState({ select: (s) => s.location.hash });
  // A new lazy component on retry: React keeps a failed one failed.
  const [Markdown, setMarkdown] = useState(loadMarkdown);
  const mdx = /\.mdx$/i.test(article.path);
  // Until the library is known to be public, no image is requested from the host.
  const isPublic = access.data?.private === false;
  const doc = (path: string, to: string) => ({
    to: "/libraries/$owner/$repo" as const,
    params: { owner, repo },
    search: { version: version.ref, path, tags },
    ...(to.length > 1 ? { hash: to.slice(1) } : {}),
  });
  return (
    <>
      {mdx && <p className="doc-notice">{t.mdxNotice}</p>}
      <RenderBoundary
        fallback={(retry) => (
          <div role="alert" className="rounded-lg bg-raised p-4">
            <p className="text-body font-medium">{t.rendererFailed}</p>
            <p className="mt-1 text-body text-muted-foreground">{t.rendererFailedHint}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="outline" onClick={onSource}>
                <Code aria-hidden="true" data-icon-motion="pop" />
                {t.viewSource}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setMarkdown(loadMarkdown());
                  retry();
                }}
              >
                <RotateCcw aria-hidden="true" data-icon-motion="refresh" />
                {c.retry}
              </Button>
            </div>
          </div>
        )}
      >
        <Suspense fallback={<TextSkeleton />}>
          <Markdown
            source={article.content}
            mdx={mdx}
            hash={hash}
            where={{
              path: article.path,
              title: article.title,
              imageSources: (p) => {
                const host = isPublic
                  ? rawUrl(library.host, library.source_url, version.commit_sha, p)
                  : undefined;
                return [assetUrl(owner, repo, version.ref, p), ...(host ? [host] : [])];
              },
              fileUrl: (p) => blobUrl(library.host, library.source_url, version.commit_sha, p),
              docLink: (path, to, children) => <Link {...doc(path, to)}>{children}</Link>,
            }}
          />
        </Suspense>
      </RenderBoundary>
    </>
  );
}

/** The file as stored, set as text, with a button to copy all of it. */
function SourceView({
  text,
  large,
  onRender,
}: {
  text: string;
  large: boolean;
  onRender: () => void;
}) {
  const t = useMessages(messages).article;
  const pre = useRef<HTMLPreElement>(null);
  return (
    <section aria-label={t.sourceText} className="mt-5">
      {large && (
        <p className="doc-notice">
          {t.largeFile(Math.round(text.length / 1000))}{" "}
          <button
            type="button"
            onClick={onRender}
            className="cursor-pointer underline underline-offset-4"
          >
            {t.renderAnyway}
          </button>
        </p>
      )}
      <div className="rounded-lg bg-code">
        <div className="flex justify-end px-1.5 pt-0.5 text-small text-muted-foreground">
          <CopyButton text={text} target={pre} what="file" />
        </div>
        <pre
          ref={pre}
          // biome-ignore lint/a11y/noNoninteractiveTabindex: a scrollable text must be reachable by keyboard
          tabIndex={0}
          className="overflow-x-auto px-4 pb-4 font-mono text-mono leading-[1.7] break-words whitespace-pre-wrap outline-none [tab-size:4] focus-visible:ring-2 focus-visible:ring-ring sm:px-6 sm:pb-6"
        >
          {text}
        </pre>
      </div>
    </section>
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
  const large = article.content.length > LARGE;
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
  const { owner, repo, library, version, path, tags } = props;
  const t = useMessages(messages).article;
  const c = useMessages(common);
  const at = { owner, repo, ref: version.ref, sha: version.commit_sha };
  const query = useQuery(articleQueryOptions(at, path));
  const missing = query.error instanceof HttpError && query.error.status === 404;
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
  if (query.isError) {
    const error = query.error;
    if (error instanceof HttpError && error.status === 404) {
      return <NotInVersion {...props} suggestions={error.closeMatches} />;
    }
    return (
      <div role="alert" className="max-w-[72ch]">
        <h2 className="text-title font-semibold">{t.loadFailed}</h2>
        <p className="mt-2 text-body text-muted-foreground">
          {error instanceof HttpError && error.code ? error.message : t.noAnswer}
        </p>
        <Button className="mt-4" onClick={() => query.refetch()}>
          <RotateCcw aria-hidden="true" data-icon-motion="refresh" />
          {c.retry}
        </Button>
      </div>
    );
  }
  return (
    <Body
      article={query.data}
      owner={owner}
      repo={repo}
      library={library}
      version={version}
      tags={props.tags}
      movedFrom={movedFrom}
    />
  );
}
