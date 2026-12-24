import { CircleAlert } from "lucide-react";
import { cn } from "@/shared/lib/utils";
import { RequestId } from "@/shared/ui/states/load-failed";

/** An error or a notice under a control. Always mounted, so a screen reader hears it arrive. */
export function LiveLine({
  id,
  error,
  cause,
  notice,
  className,
}: {
  id?: string;
  error: string | undefined;
  /** The failure behind `error`: a server error shows its request ID. */
  cause: unknown;
  notice: string | undefined;
  className: string;
}) {
  const text = error ?? notice;
  return (
    <p
      id={id}
      role="status"
      className={cn(
        "flex items-start gap-1.5 text-small [overflow-wrap:anywhere]",
        error ? "text-destructive" : "text-muted-foreground",
        text ? className : "sr-only",
      )}
    >
      {error && <CircleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />}
      <span className="min-w-0">
        {text}
        <RequestId error={cause} />
      </span>
    </p>
  );
}
