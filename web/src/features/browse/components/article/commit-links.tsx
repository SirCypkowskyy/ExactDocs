import { ArrowUpRight } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { proofLink, proofUnderline } from "../../constants";
import { messages } from "../../messages";
import {
  commitUrl,
  hostName,
  type LibraryDetail,
  safeHref,
  shortSha,
  type Version,
} from "../../model/browse";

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
        <a href={file} target="_blank" rel="noopener noreferrer" className={proofLink}>
          <span className={proofUnderline}>{t.viewFileOn(host)}</span>
          <ArrowUpRight aria-hidden="true" data-icon-motion="out" className="size-3.5" />
          <span className="sr-only">{t.atCommit(shortSha(version.commit_sha))}</span>
        </a>
      )}
      {commit ? (
        <a href={commit} target="_blank" rel="noopener noreferrer" className={proofLink}>
          <span className={proofUnderline}>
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
