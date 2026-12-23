import { Ban, Check, X } from "lucide-react";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { ADD_STEPS, CURRENT_STEP } from "../constants";
import { addMessages } from "../messages/add";

/** Where the person is in adding a library; each phase is one step further along. */
export type AddPhase = "check" | "choose" | "import" | "done" | "failed" | "cancelled";

type State = "done" | "current" | "upcoming" | "failed" | "cancelled";

function stateOf(index: number, phase: AddPhase): State {
  if ((phase === "failed" || phase === "cancelled") && index === 3) return phase;
  if (index < CURRENT_STEP[phase]) return "done";
  return index === CURRENT_STEP[phase] ? "current" : "upcoming";
}

/**
 * The steps of adding a library as a station line (DESIGN.md, The idea): a ring per step, filled
 * for the one you are on, a tick for the ones behind. On a phone it folds to one line and a bar.
 */
export function AddSteps({ phase }: { phase: AddPhase }) {
  const t = useMessages(addMessages).steps;
  const current = Math.min(CURRENT_STEP[phase], ADD_STEPS.length - 1);
  const currentStep = ADD_STEPS[current];
  return (
    <>
      <div className="mb-6 lg:hidden">
        <p className="text-body">
          <span className="text-muted-foreground tabular-nums">
            {t.stepOf(current + 1, ADD_STEPS.length)}
          </span>
          <span className="font-medium">{currentStep && t[currentStep].label}</span>
        </p>
        <div aria-hidden="true" className="mt-2 flex gap-1">
          {ADD_STEPS.map((step, i) => (
            <span
              key={step}
              className={cn(
                "h-1 flex-1 rounded-full transition-colors duration-(--dur) ease-(--ease-out)",
                stateOf(i, phase) === "upcoming" ? "bg-secondary" : "bg-route",
                stateOf(i, phase) === "cancelled" && "bg-input",
                stateOf(i, phase) === "failed" && "bg-destructive",
              )}
            />
          ))}
        </div>
      </div>
      <nav aria-label={t.label} className="hidden lg:block">
        <ol className="sticky top-17">
          {ADD_STEPS.map((step, i) => {
            const state = stateOf(i, phase);
            return (
              <li
                key={step}
                aria-current={state === "current" ? "step" : undefined}
                className="relative pb-6 pl-8 last:pb-0 before:absolute before:top-2 before:bottom-0 before:left-[9px] before:w-0.5 before:bg-rule last:before:hidden data-[state=done]:before:bg-route"
                data-state={state}
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute top-0.5 left-0 flex size-5 items-center justify-center rounded-full border-2 bg-background transition-colors duration-(--dur) ease-(--ease-out)",
                    (state === "upcoming" || state === "cancelled") && "border-input",
                    state === "current" && "border-route",
                    state === "done" && "border-route bg-route text-route-foreground",
                    state === "failed" &&
                      "border-destructive bg-destructive text-white dark:text-background",
                  )}
                >
                  {state === "done" && <Check className="size-3" strokeWidth={3} />}
                  {state === "failed" && <X className="size-3" strokeWidth={3} />}
                  {state === "cancelled" && <Ban className="size-3 text-muted-foreground" />}
                  {state === "current" && <span className="size-2 rounded-full bg-route" />}
                </span>
                <p
                  className={cn(
                    "text-body",
                    state === "upcoming" ? "text-muted-foreground" : "font-medium",
                  )}
                >
                  {t[step].label}
                  <span className="sr-only">
                    {state !== "current" && state !== "upcoming" && t[state]}
                  </span>
                </p>
                <p className="text-small text-muted-foreground">{t[step].hint}</p>
              </li>
            );
          })}
        </ol>
      </nav>
    </>
  );
}
