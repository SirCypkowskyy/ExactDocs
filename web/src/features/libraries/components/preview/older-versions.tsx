import { RotateCcw } from "lucide-react";
import { common, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { FieldError } from "@/shared/ui/states/field-error";
import type { Extra } from "../../hooks/use-preview";
import { addMessages } from "../../messages/add";
import type { Context7 } from "../../model/add-library";
import { JobLine } from "../progress/job-line";

/* The older versions context7.json offers: ticked in the preview, then followed as they import. */

interface VersionsProps {
  versions: Context7["previous_versions"];
  /** The ref picked above: it is imported anyway, so it is not offered again. */
  current: string | null;
  selected: ReadonlySet<string>;
  onSelect: (tag: string, on: boolean) => void;
}

/** The older tags `previousVersions` offers: ticked ones are imported once the library is added. */
export function OlderVersions({ versions: all, current, selected, onSelect }: VersionsProps) {
  const t = useMessages(addMessages).preview.older;
  const versions = all.filter((v) => v.tag !== current);
  if (versions.length === 0) return null;
  return (
    <fieldset className="mt-5" aria-describedby="older-hint">
      <legend className="text-body font-medium">{t.legend}</legend>
      <p id="older-hint" className="mt-1 text-body text-muted-foreground">
        {t.hint}
      </p>
      <ul className="mt-2 space-y-1">
        {versions.map((v) => (
          <li key={v.tag}>
            <label className="-ml-2 inline-flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-2 hover:bg-accent md:min-h-9">
              <input
                type="checkbox"
                checked={selected.has(v.tag)}
                onChange={(e) => onSelect(v.tag, e.target.checked)}
                className="size-4 accent-primary"
              />
              <span className="font-mono text-mono [overflow-wrap:anywhere]">{v.tag}</span>
              {v.title && <span className="text-body text-muted-foreground">{v.title}</span>}
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

/** The older versions ticked in the preview, each a line of its own under the library's import. */
export function ExtraVersions({
  extras,
  libraryId,
  onRetry,
}: {
  extras: readonly Extra[];
  libraryId: string;
  onRetry: (tag: string) => void;
}) {
  const t = useMessages(addMessages).preview.older;
  const c = useMessages(common);
  if (extras.length === 0) return null;
  return (
    <section aria-labelledby="extras-title" className="mt-8">
      <h3 id="extras-title" className="text-section font-semibold">
        {t.title}
      </h3>
      <ul className="mt-3 space-y-4">
        {extras.map((x) => (
          <li key={x.tag}>
            {/* Focus lands here when Try again unmounts its button: the row stays, its state changes. */}
            <p
              data-tag-name
              tabIndex={-1}
              className="w-fit rounded font-mono text-mono outline-none [overflow-wrap:anywhere] focus-visible:ring-2 focus-visible:ring-ring"
            >
              {x.tag}
            </p>
            {x.jobId ? (
              <JobLine jobId={x.jobId} label={`${libraryId} ${x.tag}`} />
            ) : x.error ? (
              <div className="flex flex-wrap items-center gap-x-3">
                <FieldError id={`extra-${x.tag}`}>{x.error}</FieldError>
                {x.retry && (
                  <Button
                    variant="ghost"
                    className="-ml-3 min-h-11 md:min-h-8"
                    aria-label={t.retry(x.tag)}
                    onClick={(e) => {
                      // The button goes away with the retry; keep the keyboard on this tag's row.
                      e.currentTarget
                        .closest("li")
                        ?.querySelector<HTMLElement>("[data-tag-name]")
                        ?.focus();
                      onRetry(x.tag);
                    }}
                  >
                    <RotateCcw aria-hidden="true" data-icon-motion="refresh" />
                    {c.retry}
                  </Button>
                )}
              </div>
            ) : (
              <p className="text-body text-muted-foreground">{t.waiting}</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
