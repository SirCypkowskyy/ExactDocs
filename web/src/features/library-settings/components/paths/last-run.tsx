import { RotateCcw } from "lucide-react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { pathsMessages } from "../../messages/paths";
import { savedHeadline } from "../../model/selection";
import type { JobViews, ReprocessJob, SavedSettings } from "../../model/settings";

/* What the last save did, and a failed re-processing to run again. */

/** What saving did, and the job re-processing every version as it runs. Focus lands here after. */
export function SavedStatus({
  saved,
  Line,
}: {
  saved: SavedSettings | undefined;
  Line: JobViews["Line"];
}) {
  const language = useLanguage();
  const t = pathsMessages[language];
  return (
    <div
      id="paths-status"
      tabIndex={-1}
      className={saved ? "mt-5 rounded outline-none" : "outline-none"}
    >
      <p role="status" className={saved ? "font-medium" : undefined}>
        {saved && <span className="fade-in">{savedHeadline(saved, language)}</span>}
      </p>
      {saved?.job_id && (
        <div className="fade-in mt-2 max-w-sm">
          <Line jobId={saved.job_id} label={t.everyVersion} />
          <p className="mt-1 text-body text-muted-foreground [overflow-wrap:anywhere]">
            {saved.versions.join(", ")}
          </p>
        </div>
      )}
    </div>
  );
}

interface RunAgainProps {
  job: ReprocessJob;
  Line: JobViews["Line"];
  lineShown: boolean;
  pending: boolean;
  onRun: () => void;
}

/** The newest re-processing failed: its line, and a way to run it again with what is stored. */
export function RunAgain({ job, Line, lineShown, pending, onRun }: RunAgainProps) {
  const t = useMessages(pathsMessages);
  const kind = job.kind === "retag" || job.kind === "rechunk" ? job.kind : "reprocess";
  return (
    <div className="fade-in mt-5 max-w-sm">
      {!lineShown && (
        <>
          <p className="font-medium">{t.lastFailed[kind]}</p>
          <div className="mt-2">
            <Line jobId={job.id} label={t.everyVersion} />
          </div>
        </>
      )}
      <Button
        type="button"
        pending={pending}
        onClick={() => {
          if (!pending) onRun();
        }}
        variant="outline"
        className="mt-3 min-w-32"
      >
        <RotateCcw aria-hidden="true" data-icon-motion="refresh" />
        {t.runAgain}
        <span className="sr-only">{t.runAgainWhat[kind]}</span>
      </Button>
    </div>
  );
}
