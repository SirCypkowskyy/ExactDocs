import { Link } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, ArrowUpRight, ChevronRight } from "lucide-react";
import { trigger } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { buttonVariants } from "@/shared/ui/button";
import { messages } from "../../messages";
import { hostName, shortSha } from "../../model/browse";
import { blobUrl } from "../../render/urls";
import { PathText } from "./path-text";
import type { ArticleViewProps } from "./props";

const secondary = buttonVariants({ variant: "outline" });

export function NotInVersion({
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
        {t.notIn(<span className="font-mono [overflow-wrap:anywhere]">{version.ref}</span>)}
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
