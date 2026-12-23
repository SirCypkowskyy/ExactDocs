import type { ReactNode } from "react";
import { useDelayedLoading } from "@/shared/lib/async/use-delayed-loading";
import { Spinner } from "@/shared/ui/spinner";

/** A control's icon, replaced by a spinner once its work takes longer than half a second. */
export function BusyIcon({ busy, children }: { busy: boolean; children?: ReactNode }) {
  return useDelayedLoading(busy) ? <Spinner className="text-muted-foreground" /> : children;
}
