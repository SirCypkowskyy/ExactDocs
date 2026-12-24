import { useQuery } from "@tanstack/react-query";
import { Link, useRouterState } from "@tanstack/react-router";
import { Code, RotateCcw } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { common, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { Skeleton as Bar } from "@/shared/ui/skeleton";
import { accessQueryOptions } from "../../api/browse-queries";
import { messages } from "../../messages";
import type { Article, LibraryDetail, Version } from "../../model/browse";
import { assetUrl, blobUrl, rawUrl } from "../../render/urls";
import { RenderBoundary } from "./render-boundary";

// The renderer (Markdown parser and all) is its own chunk: the tree and the overview do not wait for it.
const loadMarkdown = () =>
  lazy(() => import("../../render/markdown").then((m) => ({ default: m.Markdown })));

/** Placeholder lines for the renderer's chunk; the article shell is already on screen. */
function TextSkeleton() {
  return (
    <div aria-hidden="true" className="pending-in space-y-3">
      {["w-11/12", "w-full", "w-4/5", "w-2/3"].map((w) => (
        <Bar key={w} className={`h-4 ${w}`} />
      ))}
    </div>
  );
}

export function RenderedText({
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
