import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/shared/lib/utils";

/** What is wrong with a field, under it: an icon and a sentence, so colour never says it alone. */
export function FieldError({
  id,
  children,
  action,
  className,
}: {
  /** The sentence's id, for the field's `aria-describedby`. */
  id: string;
  children: ReactNode;
  /** A way on from the error (a link), after its text but not part of the description. */
  action?: ReactNode;
  className?: string;
}) {
  return (
    <p
      className={cn(
        "fade-in flex items-start gap-1.5 text-small font-medium text-destructive",
        className,
      )}
    >
      <CircleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        <span id={id}>{children}</span>
        {action && <> {action}</>}
      </span>
    </p>
  );
}
