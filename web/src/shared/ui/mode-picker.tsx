import { ExternalLink, Info } from "lucide-react";
import { useId } from "react";
import { MODE_GUIDES } from "@/shared/config/retrieval-modes";
import { modeBox, modeRow } from "@/shared/config/ui";
import { useMessages } from "@/shared/lib/i18n";
import {
  disabledReason,
  type ModeStatus,
  modeHelp,
  modeWords,
  type RetrievalMode,
} from "@/shared/lib/retrieval-modes";
import { cn } from "@/shared/lib/utils";
import { IconButton } from "./button";
import { guideUrl } from "./page-help";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";
import { FieldError } from "./states/field-error";

/*
 * The one retrieval-mode picker (#731): a library's mode, an account's own, the instance's and
 * the modes of a mode rule all list the modes the same way.
 *
 * Each row is a native radio or checkbox with the mode's name and one line on what it does. A
 * mode that cannot be chosen stays in the list, dimmed, with the reason written beside it and
 * announced with it (`aria-describedby`); it keeps its place in the tab order (`aria-disabled`,
 * not `disabled`), so a keyboard or screen-reader user reaches the reason too. The "About" button
 * opens a popover with the whole explanation: a popover, not a tooltip, because it holds more
 * than the control's name and has to open by tap and by keyboard as well as by mouse.
 */

type Shared = {
  /** The id of the first choice, for a form that moves focus to the field it refuses. */
  id?: string | undefined;
  /** What is being chosen ("Retrieval mode"); the group's accessible name. */
  legend: string;
  hint?: string | undefined;
  error?: string | undefined;
  /** The failure behind `error`, when saving the choice failed. */
  cause?: unknown;
  /** Every mode with whether it can run and whether this account may use it. */
  modes: readonly ModeStatus[];
  /** Shown, not changeable (the instance's mode, set in the configuration). */
  readOnly?: boolean | undefined;
  /** Why a mode with nothing missing still cannot run here ("AI is off for this library"). */
  offReason?: string | undefined;
  className?: string | undefined;
};

type Single = Shared & {
  multiple?: false;
  /** The chosen mode; `""` is the first row, "no mode of its own". */
  value: RetrievalMode | "";
  onChange: (value: RetrievalMode | "") => void;
  /** The first row's words: what applies when no mode is chosen here. */
  inherit: { label: string; hint?: string | undefined };
};

type Multiple = Shared & {
  multiple: true;
  value: readonly RetrievalMode[];
  onChange: (value: RetrievalMode[]) => void;
  /** Modes that are always on and cannot be unticked (`bm25` in a mode rule), with why. */
  locked?: Partial<Record<RetrievalMode, string>> | undefined;
};

export function ModePicker(props: Single | Multiple) {
  const { legend, hint, error, modes, readOnly, offReason, className } = props;
  const firstId = props.id;
  const words = useMessages(modeWords);
  const texts = useMessages(modeHelp);
  const id = useId();
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  const chosen = (mode: RetrievalMode) =>
    props.multiple ? props.value.includes(mode) : props.value === mode;

  const pick = (mode: RetrievalMode) => {
    if (!props.multiple) return props.onChange(mode);
    const next = new Set(props.value);
    if (!next.delete(mode)) next.add(mode);
    // In the modes' own order, whatever order they were ticked in.
    props.onChange(modes.map((m) => m.mode).filter((m) => next.has(m)));
  };

  return (
    <fieldset
      aria-describedby={described || undefined}
      aria-invalid={error ? true : undefined}
      className={cn("min-w-0", className)}
    >
      <legend className="text-body font-medium">{legend}</legend>
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-small text-muted-foreground">
          {hint}
        </p>
      )}
      <ul className="mt-2 divide-y divide-rule rounded-lg border border-border px-4">
        {!props.multiple && (
          <li className={modeRow}>
            <label
              className={cn("flex min-w-0 flex-1 items-start gap-3", !readOnly && "cursor-pointer")}
            >
              <input
                id={firstId}
                type="radio"
                name={id}
                checked={props.value === ""}
                aria-disabled={readOnly || undefined}
                aria-labelledby={`${id}-inherit-name`}
                aria-describedby={props.inherit.hint ? `${id}-inherit-hint` : undefined}
                onChange={() => !readOnly && props.onChange("")}
                className={cn(modeBox, readOnly ? "cursor-not-allowed" : "cursor-pointer")}
              />
              <span className="min-w-0">
                <span id={`${id}-inherit-name`} className="block text-body font-medium">
                  {props.inherit.label}
                </span>
                {props.inherit.hint && (
                  <span
                    id={`${id}-inherit-hint`}
                    className="block text-small text-muted-foreground"
                  >
                    {props.inherit.hint}
                  </span>
                )}
              </span>
            </label>
          </li>
        )}
        {modes.map((status, index) => {
          const mode = status.mode;
          const text = texts[mode];
          const isChosen = chosen(mode);
          const lock = props.multiple ? props.locked?.[mode] : undefined;
          const reason = disabledReason(status, words, offReason);
          // A chosen mode that can no longer be chosen may still be given up.
          const fixed = readOnly || lock !== undefined || (reason !== undefined && !isChosen);
          const note = reason ?? lock;
          return (
            <li key={mode} className={modeRow}>
              <label
                className={cn(
                  "flex min-w-0 flex-1 items-start gap-3",
                  fixed ? "cursor-not-allowed" : "cursor-pointer",
                )}
              >
                <input
                  id={props.multiple && index === 0 ? firstId : undefined}
                  type={props.multiple ? "checkbox" : "radio"}
                  name={id}
                  value={mode}
                  checked={lock !== undefined || isChosen}
                  aria-disabled={fixed || undefined}
                  // Named by the mode alone; the line under it and the reason are its description.
                  aria-labelledby={`${id}-${mode}-name`}
                  aria-describedby={`${id}-${mode}-does${note ? ` ${id}-${mode}-note` : ""}`}
                  onChange={() => !fixed && pick(mode)}
                  className={cn(modeBox, fixed ? "cursor-not-allowed" : "cursor-pointer")}
                />
                <span className={cn("min-w-0", reason && "text-muted-foreground")}>
                  <span className="flex flex-wrap items-baseline gap-x-2">
                    <span id={`${id}-${mode}-name`} className="text-body font-medium">
                      {text.name}
                    </span>
                    {note && (
                      <span id={`${id}-${mode}-note`} className="text-small font-medium">
                        {note}
                      </span>
                    )}
                  </span>
                  <span
                    id={`${id}-${mode}-does`}
                    className="block text-small text-muted-foreground"
                  >
                    {text.does}
                  </span>
                </span>
              </label>
              <Popover>
                <PopoverTrigger asChild>
                  <IconButton
                    label={words.about(text.name)}
                    size="icon-sm"
                    className="-my-1 flex-none"
                  >
                    <Info aria-hidden="true" />
                  </IconButton>
                </PopoverTrigger>
                <PopoverContent
                  align="end"
                  aria-labelledby={`${id}-${mode}-about`}
                  className="w-80 max-w-[calc(100vw-2rem)]"
                >
                  <h3 id={`${id}-${mode}-about`} className="text-body font-semibold">
                    {text.name}
                  </h3>
                  <dl className="mt-2 flex flex-col gap-2.5 text-small">
                    {(["does", "helps", "costs", "benchmark"] as const).map((part) => (
                      <div key={part}>
                        <dt className="font-medium">{words[part]}</dt>
                        <dd className="text-muted-foreground">{text[part]}</dd>
                      </div>
                    ))}
                  </dl>
                  <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-rule pt-3 text-small">
                    {(["defaults", "results"] as const).map((guide) => (
                      <a
                        key={guide}
                        href={guideUrl(MODE_GUIDES[guide])}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-8 items-center gap-1.5 rounded font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {words[guide]}
                        <ExternalLink aria-hidden="true" className="size-3.5" />
                        <span className="sr-only">{words.newTab}</span>
                      </a>
                    ))}
                  </p>
                </PopoverContent>
              </Popover>
            </li>
          );
        })}
      </ul>
      {error && (
        <FieldError id={`${id}-error`} cause={props.cause} className="mt-2">
          {error}
        </FieldError>
      )}
    </fieldset>
  );
}
