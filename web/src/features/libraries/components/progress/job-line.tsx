import { useMessages } from "@/shared/lib/i18n";
import { FormAlert } from "@/shared/ui/form-alert";
import { useImportJob } from "../../hooks/use-import-job";
import { useRefreshListsWhen } from "../../hooks/use-refresh-lists";
import { progressMessages } from "../../messages/progress";
import { skippedLabel, summarizeProblems } from "../../model/skipped";
import { CancelJob } from "../cancel-job";
import { kindOf, phaseText } from "./phase";
import { Meter, Status } from "./status";

/** One job (an import, or a library re-processed) as a single quiet line with its bar, for a list of jobs (a re-sync queues one per branch). */
export function JobLine({ jobId, label }: { jobId: string; label: string }) {
  const t = useMessages(progressMessages);
  const { job, state, finished, known, stopped, lostContact } = useImportJob(jobId);
  const skipped = skippedLabel(summarizeProblems(job?.problems ?? []));
  const kind = kindOf(job?.kind);
  useRefreshListsWhen(finished);
  if (stopped) {
    const { message = t.lineGone(label), link } = stopped;
    return <FormAlert id={`job-${jobId}`} tone="info" message={message} link={link} />;
  }
  return (
    <div className="text-body">
      {/* Heard once per phase, never per file. */}
      <p role="status" className="sr-only">
        {finished &&
          `${label}: ${phaseText(t.kinds[kind], state, job?.done ?? 0, skipped, job?.error ?? null)}`}
      </p>
      <Status job={job} state={state} known={known} skipped={skipped} kind={kind} />
      {lostContact && <p className="text-muted-foreground">{t.lostContact}</p>}
      {!finished && <Meter id={label} job={job} state={state} known={known} kind={kind} />}
      {job && <CancelJob job={job} label={label} />}
      {state === "failed" && job?.error && (
        <p className="mt-1 text-small text-muted-foreground [overflow-wrap:anywhere]">
          {job.error}
        </p>
      )}
    </div>
  );
}
