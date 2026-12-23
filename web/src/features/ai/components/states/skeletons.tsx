import { card } from "@/shared/config/recipes";
import { modeRow } from "@/shared/config/ui";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Skeleton } from "@/shared/ui/skeleton";
import { SKELETON_MODES, SKELETON_ROLES } from "../../constants";
import { messages } from "../../messages";

/** Two cards of a list while it loads. */
export function CardSkeleton({ label }: { label: string }) {
  return (
    <div aria-busy="true" className="pending-in flex flex-col gap-3">
      <span className="sr-only">{label}</span>
      {[0, 1].map((i) => (
        <div key={i} className={cn(card, "flex flex-col gap-2.5 p-4")}>
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-4 w-64 max-w-full" />
        </div>
      ))}
    </div>
  );
}

/** The roles by name, their models and thinking levels still to come. */
export function RolesSkeleton() {
  const t = useMessages(messages);
  return (
    <div aria-busy="true" className="pending-in">
      <span className="sr-only">{t.providers.loadingRoles}</span>
      <dl
        className={cn(card, "grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2.5 p-4 text-body")}
      >
        {SKELETON_ROLES.map((role) => (
          <div key={role} className="contents">
            <dt className="font-medium">{t.roles[role]}</dt>
            <dd>
              <Skeleton className="my-0.5 h-4 w-48 max-w-full" />
              {(role === "llm" || role === "judge") && (
                <div className="mt-3 flex max-w-sm flex-col gap-2">
                  <span className="font-medium">{t.thinking.label[role]}</span>
                  <Skeleton className="h-11 w-full fine:h-9" />
                  <Skeleton className="h-12 w-full" />
                </div>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** A mode picker's list while the modes load, under the words it will have. */
export function ModePickerSkeleton({
  label,
  legend,
  hint,
}: {
  label: string;
  legend: string;
  hint?: string;
}) {
  return (
    <div aria-busy="true" className="pending-in min-w-0">
      <span className="sr-only">{label}</span>
      <p className="text-body font-medium">{legend}</p>
      {hint && <p className="mt-1 text-small text-muted-foreground">{hint}</p>}
      <div className="mt-2 divide-y divide-rule rounded-lg border border-border px-4">
        {SKELETON_MODES.map((row) => (
          <div key={row} className={modeRow}>
            <Skeleton className="mt-0.5 size-4 flex-none rounded-full" />
            <div className="flex min-w-0 flex-1 flex-col gap-2 pt-0.5">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-4 w-full max-w-80" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
