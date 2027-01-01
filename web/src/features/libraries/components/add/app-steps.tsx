import { ArrowDown, ArrowRight, Check } from "lucide-react";
import type { ReactNode } from "react";
import { card } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { buttonVariants } from "@/shared/ui/button";
import { InstallLink } from "@/shared/ui/github-app/install-link";
import { addMessages } from "../../messages/add";
import { appStepsMessages } from "../../messages/app-steps";
import { type AppPlace, ownerAndName } from "../../model/add-library";

type State = "done" | "current" | "upcoming";

/** The step's ring, and the arrow to the next one: across, or down on a phone. */
function Track({ number, state, last }: { number: number; state: State; last: boolean }) {
  const passed = state === "done";
  const line = cn(
    "transition-colors duration-(--dur) ease-(--ease-out)",
    passed ? "bg-route" : "bg-input",
  );
  const head = cn("size-4 shrink-0", passed ? "text-route" : "text-muted-foreground");
  return (
    <span aria-hidden="true" className="flex shrink-0 flex-col items-center sm:flex-row">
      <span
        className={cn(
          "flex size-7 shrink-0 items-center justify-center rounded-full border-2 bg-background text-small font-semibold tabular-nums transition-colors duration-(--dur) ease-(--ease-out)",
          state === "upcoming" && "border-input text-muted-foreground",
          state === "current" && "border-route",
          passed && "border-route bg-route text-route-foreground",
        )}
      >
        {passed ? <Check data-icon-motion="draw" className="size-4" strokeWidth={3} /> : number}
      </span>
      {!last && (
        <>
          <span
            className={cn(
              line,
              "mt-1.5 min-h-3 w-0.5 flex-1 sm:mt-0 sm:ml-2 sm:h-0.5 sm:min-h-0 sm:w-auto",
            )}
          />
          <ArrowDown className={cn(head, "-mt-2 mb-1.5 sm:hidden")} />
          <ArrowRight className={cn(head, "mr-2 -ml-2 hidden sm:block")} />
        </>
      )}
    </span>
  );
}

function Step({
  number,
  state,
  title,
  hint,
  children,
}: {
  number: 1 | 2 | 3;
  state: State;
  title: string;
  hint: string;
  children?: ReactNode;
}) {
  const t = useMessages(addMessages);
  const last = number === 3;
  return (
    <li
      aria-current={state === "current" ? "step" : undefined}
      className="flex gap-3 sm:min-w-0 sm:flex-1 sm:flex-col sm:gap-2"
    >
      <Track number={number} state={state} last={last} />
      <div className={cn("min-w-0 sm:pr-3 sm:pb-0", !last && "pb-3")}>
        <p
          className={cn(
            "text-body",
            state === "upcoming" ? "text-muted-foreground" : "font-medium",
          )}
        >
          {title}
          {state === "done" && <span className="sr-only">{t.steps.done}</span>}
        </p>
        <p className="mt-0.5 text-small text-muted-foreground [overflow-wrap:anywhere]">{hint}</p>
        {children && <div className="mt-2">{children}</div>}
      </div>
    </li>
  );
}

interface Where {
  /** The address typed now. */
  url: string;
  /** The app has read this repository: every step is behind, unless it was refused since. */
  read: boolean;
  /** The app was refused because it isn't installed there, whatever GitHub said before. */
  install: boolean;
  /** Which app reads this repository, once GitHub said (`asking` until then). */
  place: AppPlace | undefined;
  asking: boolean;
  /** The instance has apps, though maybe none for this repository's owner. */
  another: boolean;
}

/** The step to do now; past the last one means every one is behind. */
function currentStep(connected: boolean, { read, install, place }: Where) {
  if (!connected) return 1;
  if (read && !install && place?.installed !== false) return 4;
  return place?.installed && !install ? 3 : 2;
}

/** What the first step says: which app reads the repository, or why one has to be connected. */
function useConnectHint(connected: boolean, { url, place, another }: Where) {
  const t = useMessages(appStepsMessages).appSteps.connect;
  if (connected) return place?.app ?? t.done;
  if (place?.lost) {
    return place.lost_because === "deleted" ? t.deleted(place.lost) : t.refused(place.lost);
  }
  if (place?.lost_because === "unreadable") return t.unreadable;
  const owner = ownerAndName(url)?.owner;
  return owner && another ? t.another(owner) : t.hint;
}

/** What the second step says to do, or that it is done. */
function useInstallHint(connected: boolean, current: number, where: Where) {
  const t = useMessages(appStepsMessages).appSteps.install;
  const name = ownerAndName(where.url)?.name;
  if (current > 2) return t.done;
  if (!name) return t.anyHint;
  if (!connected) return t.hint(name);
  if (where.asking) return t.asking;
  if (where.place?.suspended) return t.paused;
  return where.place ? `${t.missing} ${t.hint(name)}` : t.unknown;
}

/**
 * The way to a repository read with a GitHub App, as three steps with arrows: connect the app,
 * install it on the repository, check. GitHub says how far it is, again after every visit there.
 * What the current step needs is right there.
 */
export function AppSteps({
  connect,
  last,
  ...where
}: Where & {
  /** Connects an app right here; undefined when one is there to read the repository. */
  connect: ReactNode;
  /** The third step where it is not the add form's check: its words, and its button once it is due. */
  last?: { title: string; hint: string; action: ReactNode };
}) {
  const t = useMessages(appStepsMessages).appSteps;
  const connected = connect === undefined;
  const current = currentStep(connected, where);
  const stateOf = (step: number): State =>
    step === current ? "current" : step < current ? "done" : "upcoming";
  const connectHint = useConnectHint(connected, where);
  const installHint = useInstallHint(connected, current, where);
  const page = where.place?.page;
  return (
    <div className={cn(card, "p-4")}>
      <ol aria-label={t.label} className="flex flex-col sm:flex-row sm:gap-1">
        <Step number={1} state={stateOf(1)} title={t.connect.title} hint={connectHint} />
        <Step number={2} state={stateOf(2)} title={t.install.title} hint={installHint}>
          {current === 2 && page && (
            <InstallLink
              href={page}
              label={where.place?.suspended ? t.install.resume : t.install.button}
              className={buttonVariants({ variant: "outline", size: "sm" })}
            />
          )}
        </Step>
        <Step
          number={3}
          state={stateOf(3)}
          title={last?.title ?? t.check.title}
          hint={current === 4 ? t.check.done : (last?.hint ?? t.check.hint)}
        >
          {current === 3 && last?.action}
        </Step>
      </ol>
      {connect && <div className="mt-4 border-t border-rule pt-4">{connect}</div>}
    </div>
  );
}
