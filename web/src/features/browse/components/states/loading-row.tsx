import type { CSSProperties } from "react";
import { useDelayedLoading } from "@/shared/lib/async/use-delayed-loading";
import { cn } from "@/shared/lib/utils";
import { Spinner } from "@/shared/ui/spinner";

/** A folder's files on their way. The row keeps its place at once and shows only when that is slow. */
export function LoadingRow({
  level,
  style,
  label,
}: {
  level: number;
  style: CSSProperties;
  label: string;
}) {
  const shown = useDelayedLoading(true);
  return (
    <div
      role="treeitem"
      tabIndex={-1}
      aria-selected="false"
      aria-disabled="true"
      aria-level={level}
      style={style}
      className={cn(
        "flex min-h-9 items-center gap-2 text-body text-muted-foreground",
        !shown && "opacity-0",
      )}
    >
      <Spinner className="ml-[18px] size-3.5" />
      {label}
    </div>
  );
}
