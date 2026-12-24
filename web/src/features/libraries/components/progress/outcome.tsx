import { Link } from "@tanstack/react-router";
import { useMessages } from "@/shared/lib/i18n";
import { FormAlert } from "@/shared/ui/form-alert";
import type { useImportJob } from "../../hooks/use-import-job";
import { progressMessages } from "../../messages/progress";
import type { Job } from "../../model/library";
import type { ProblemSummary } from "../../model/skipped";
import { CancelJob } from "../cancel-job";
import { SkippedList } from "../skipped-list";
import { Meter, Status } from "./status";

function Failure({
  job,
  variant,
  id,
}: {
  job: Job | undefined;
  variant: "library" | "version";
  id: string;
}) {
  const t = useMessages(progressMessages);
  const [, owner = "", repo = ""] = id.split("/");
  return (
    <div className="mt-5">
      <p>
        {variant === "library"
          ? t.libraryFailed((text) => (
              <Link
                to="/libraries/$owner/$repo/settings"
                params={{ owner, repo }}
                className="rounded underline decoration-route/40 underline-offset-4 outline-none hover:decoration-route focus-visible:ring-2 focus-visible:ring-ring"
              >
                {text}
              </Link>
            ))
          : t.versionFailed}
      </p>
      <p className="mt-4 text-body font-medium">{t.serverDetails}</p>
      <pre className="mt-1.5 overflow-x-auto whitespace-pre-wrap rounded-md bg-secondary px-3 py-3 font-mono text-mono [overflow-wrap:anywhere]">
        {job?.error ?? t.noReason}
      </pre>
    </div>
  );
}

interface OutcomeProps {
  id: string;
  watch: ReturnType<typeof useImportJob>;
  skipped: string;
  summary: ProblemSummary;
  variant: "library" | "version";
}

/** What the job has to say right now: progress, the failure, or the files it skipped. */
export function Outcome({ id, watch, skipped, summary, variant }: OutcomeProps) {
  const t = useMessages(progressMessages);
  const { job, state, finished, known, stopped, lostContact } = watch;
  return (
    <>
      {stopped ? (
        <div className="mt-6">
          <FormAlert id="progress-alert" {...stopped} message={stopped.message ?? t.gone} />
        </div>
      ) : (
        <div className="mt-6">
          <div className="flex items-baseline justify-between gap-4 text-body">
            <Status job={job} state={state} known={known} skipped={skipped} />
            {lostContact && <p className="text-muted-foreground">{t.lostContact}</p>}
            {state === "running" && known && job && (
              <p className="text-muted-foreground tabular-nums">
                {Math.round((job.done / job.total) * 100)}%
              </p>
            )}
          </div>
          {!finished && <Meter id={id} job={job} state={state} known={known} />}
          {job && <CancelJob job={job} label={t.cancelLabel(id)} />}
        </div>
      )}
      {state === "failed" && <Failure job={job} variant={variant} id={id} />}
      {finished && <SkippedList summary={summary} />}
    </>
  );
}
