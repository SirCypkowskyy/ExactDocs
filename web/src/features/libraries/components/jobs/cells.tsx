import { formatDuration } from "@/shared/lib/format";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { useNow } from "@/shared/lib/use-now";
import { Person, Progress, StateBadge } from "@/shared/ui/data-table/cells";
import { Tooltip } from "@/shared/ui/tooltip";
import { jobsMessages } from "../../messages/jobs";
import type { Job } from "../../model/library";
import { nameOf, unitOf } from "./words";

export function StateCell({ job }: { job: Job }) {
  const t = useMessages(jobsMessages);
  return (
    <span className="flex max-w-72 flex-col items-start gap-1 [overflow-wrap:anywhere] md:min-w-40">
      <StateBadge state={job.state} label={nameOf(t.states, job.state)} />
      {job.state === "failed" && job.error_code && (
        <Tooltip label={job.error ?? job.error_code}>
          <span className="font-mono text-small text-muted-foreground">
            {job.error_code}
            {job.error && <span className="sr-only">: {job.error}</span>}
          </span>
        </Tooltip>
      )}
      {job.state === "failed" && !job.error_code && job.error && (
        <span className="text-small text-muted-foreground">{job.error}</span>
      )}
      {job.state === "cancelled" && job.cancelled_by && (
        <span className="text-small text-muted-foreground">{t.cancelledBy(job.cancelled_by)}</span>
      )}
      {job.state === "running" && job.cancelled_at && (
        <span className="text-small text-muted-foreground">{t.stopping}</span>
      )}
    </span>
  );
}

export function ProgressCell({ job }: { job: Job }) {
  const t = useMessages(jobsMessages);
  const skipped = job.problems.filter((p) => p.is_skip).length;
  if (job.state === "queued") return <span className="text-muted-foreground">–</span>;
  return (
    <span className="flex flex-col gap-1">
      <Progress
        done={job.done}
        total={job.total}
        unit={unitOf(job.kind)}
        label={t.progressOf(nameOf(t.kinds, job.kind), job.library)}
        meter={job.state === "running"}
      />
      {skipped > 0 && (
        <span className="text-small text-muted-foreground">{t.skipped(skipped)}</span>
      )}
    </span>
  );
}

/** The person whose request queued the job; the instance's own work, or nobody recorded, muted. */
export function StartedBy({ job }: { job: Job }) {
  const t = useMessages(jobsMessages);
  if (job.created_by)
    return (
      <Person name={job.created_by.username}>
        {job.created_by.via === "mcp" && (
          <span className="shrink-0 text-small text-muted-foreground">{t.viaMcp}</span>
        )}
      </Person>
    );
  if (job.origin === "auto") return <span className="text-muted-foreground">{t.automatic}</span>;
  return (
    <Tooltip label={t.notRecordedHint}>
      <span className="text-muted-foreground">
        {t.notRecorded}
        <span className="sr-only">: {t.notRecordedHint}</span>
      </span>
    </Tooltip>
  );
}

export function Took({ job }: { job: Job }) {
  const t = useMessages(jobsMessages);
  const language = useLanguage();
  const now = useNow(30_000);
  if (!job.started_at) return <span className="text-muted-foreground">–</span>;
  const start = Date.parse(job.started_at);
  if (job.state === "running") {
    return (
      <span className="whitespace-nowrap text-muted-foreground">
        {t.runningFor(formatDuration(now - start, language))}
      </span>
    );
  }
  if (!job.finished_at) return <span className="text-muted-foreground">–</span>;
  return (
    <span className="num whitespace-nowrap">
      {formatDuration(Date.parse(job.finished_at) - start, language)}
    </span>
  );
}
