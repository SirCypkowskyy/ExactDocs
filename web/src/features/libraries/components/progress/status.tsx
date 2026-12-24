import { Check, CircleAlert } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { type JobKindKey, progressMessages } from "../../messages/progress";
import type { Job } from "../../model/library";
import type { JobWords } from "./phase";

/* How far a job got: a line of text and a bar. */

interface StatusProps {
  job: Job | undefined;
  state: string;
  known: boolean;
  skipped: string;
  kind?: JobKindKey;
}

export function Status({ job, state, known, skipped, kind = "import" }: StatusProps) {
  const t = useMessages(progressMessages);
  const w = t.kinds[kind];
  const done = job?.done ?? 0;
  const total = job?.total ?? 0;
  if (state === "queued") return <p>{t.waitingForWorker}</p>;
  if (state === "running") {
    return <p className="tabular-nums">{known ? w.progress(done, total) : w.starting}</p>;
  }
  if (state === "succeeded") {
    return (
      <p className="inline-flex items-center gap-1.5 text-body font-medium">
        <Check aria-hidden="true" data-icon-motion="draw" className="size-4 text-route" />
        {w.doneCount(done, skipped)}
      </p>
    );
  }
  return (
    <Ended
      job={job}
      done={done}
      total={total}
      known={known}
      w={w}
      countsVersions={kind !== "import"}
    />
  );
}

/** A job that stopped before its end: someone cancelled it, or it failed. */
function Ended(props: {
  job: Job | undefined;
  done: number;
  total: number;
  known: boolean;
  w: JobWords;
  countsVersions: boolean;
}) {
  const { job, done, total, known, w, countsVersions } = props;
  if (job?.state !== "cancelled") {
    return <Failed done={done} total={total} known={known} w={w} countsVersions={countsVersions} />;
  }
  return (
    <p className="text-section font-medium">
      {w.cancelledAfter(job.cancelled_by ?? null, done, known ? total : null)}
    </p>
  );
}

/** How a failed job ended. A version-counted job goes on past a failed version: at its end, it did not stop. */
function Failed({
  done,
  total,
  known,
  w,
  countsVersions,
}: {
  done: number;
  total: number;
  known: boolean;
  w: JobWords;
  countsVersions: boolean;
}) {
  const triedAll = countsVersions && known && done >= total;
  return (
    <p className="inline-flex items-center gap-1.5 text-body font-medium text-destructive">
      <CircleAlert aria-hidden="true" data-icon-motion="alert" className="size-4" />
      {triedAll ? w.triedAll(total) : w.stoppedAfter(done, known ? total : null)}
    </p>
  );
}

interface MeterProps {
  id: string;
  /** Import, re-processing…: names the bar. */
  kind?: JobKindKey;
  job: Job | undefined;
  state: string;
  known: boolean;
}

/** The bar is for waiting; once the import is over the status line says everything. */
export function Meter({ id, job, state, known, kind = "import" }: MeterProps) {
  const t = useMessages(progressMessages);
  const pct = known && job ? Math.min(1, job.done / job.total) : 0;
  return (
    <div
      role="progressbar"
      aria-label={t.kinds[kind].meter(id)}
      aria-valuemin={0}
      aria-valuemax={known ? job?.total : undefined}
      aria-valuenow={known ? job?.done : undefined}
      aria-valuetext={known && job ? t.valueText(job.done, job.total) : undefined}
      className="mt-2 h-2 w-full overflow-hidden rounded-full bg-secondary"
    >
      <div
        className={cn(
          "h-full rounded-full bg-route",
          known
            ? "origin-left transition-transform duration-(--dur-slow) ease-(--ease-out) motion-reduce:transition-none"
            : state === "queued" || state === "running"
              ? "sweep w-1/3"
              : "",
        )}
        style={known ? { transform: `scaleX(${pct})`, width: "100%" } : undefined}
      />
    </div>
  );
}
