import { Link } from "@tanstack/react-router";
import { ArrowLeft, Plus } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";
import { toast } from "sonner";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button, buttonVariants } from "@/shared/ui/button";
import { useImportJob } from "../hooks/use-import-job";
import { useRefreshListsWhen } from "../hooks/use-refresh-lists";
import { progressMessages } from "../messages/progress";
import type { AddedLibrary } from "../model/add-library";
import { type Job, shortSha } from "../model/library";
import { skippedLabel, summarizeProblems } from "../model/skipped";
import { Heading } from "./progress/heading";
import { Outcome } from "./progress/outcome";
import { phaseText } from "./progress/phase";

const backLink = (primary: boolean) => cn(buttonVariants(primary ? {} : { variant: "ghost" }));

interface Props {
  /** A new library, or a version added to one: both answer with the same fields. */
  added: Pick<AddedLibrary, "library_id" | "ref" | "commit_sha" | "job_id">;
  /** Present when a whole new library was added: offers another one once this import is done. */
  onAddAnother?: (() => void) | undefined;
  /** Shown in place of the default buttons once the import is over. */
  finish?: ReactNode;
  /** More to watch under this import (older versions queued with it), above the buttons. */
  children?: ReactNode;
}

/** The result of an import is said once as a toast too: the person may have left the page. */
function useToastWhenOver(
  state: string,
  job: Job | undefined,
  skipped: string,
  libraryId: string,
  ref: string,
  library: boolean,
) {
  const t = useMessages(progressMessages).toast;
  const told = useRef(false);
  useEffect(() => {
    if (told.current || (state !== "succeeded" && state !== "failed")) return;
    told.current = true;
    const what = library ? libraryId : ref;
    if (state === "succeeded") {
      toast.success(t.imported(what), { description: t.importedDetail(job?.done ?? 0, skipped) });
    } else {
      toast.error(t.failed(what), { description: job?.error ?? undefined });
    }
  }, [state, job, skipped, libraryId, ref, library, t]);
}

function Actions({
  over,
  succeeded,
  onAddAnother,
  finish,
}: {
  over: boolean;
  succeeded: boolean;
  onAddAnother: (() => void) | undefined;
  finish: ReactNode;
}) {
  const t = useMessages(progressMessages);
  // Inside another page the exit is that page's own (Close), from the first second.
  return finish ? (
    <div
      className={cn(
        "flex flex-col-reverse gap-2 sm:flex-row sm:justify-end",
        over ? "fade-in mt-8" : "mt-6",
      )}
    >
      {finish}
    </div>
  ) : over ? (
    <div className="fade-in mt-8 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
      {succeeded && onAddAnother && (
        <Button variant="ghost" onClick={onAddAnother}>
          <Plus aria-hidden="true" data-icon-motion="turn" />
          {t.addAnother}
        </Button>
      )}
      <Link to="/" className={backLink(true)}>
        <ArrowLeft aria-hidden="true" data-icon-motion="back" />
        {t.backToLibraries}
      </Link>
    </div>
  ) : (
    <div className="mt-6">
      <p className="text-body text-muted-foreground">{t.canLeave}</p>
      <Link to="/" className={cn(backLink(false), "mt-2 -ml-3")}>
        <ArrowLeft aria-hidden="true" data-icon-motion="back" />
        {t.backToLibraries}
      </Link>
    </div>
  );
}

/** Under the heading: the ref and commit; for a version, the library it belongs to instead of its ref. */
function Subline({ added, library }: { added: Props["added"]; library: boolean }) {
  const t = useMessages(progressMessages);
  return (
    <p className="mt-2 text-muted-foreground">
      <span className="font-mono text-mono [overflow-wrap:anywhere]">
        {library ? added.ref : added.library_id}
      </span>
      <span aria-hidden="true"> · </span>
      <span className="font-mono text-mono">{shortSha(added.commit_sha)}</span>
      <span className="sr-only">{t.commit}</span>
    </p>
  );
}

/** Watches the import job of a library that was just added, including the files it skipped. */
export function ImportProgress({ added, onAddAnother, finish, children }: Props) {
  const language = useLanguage();
  const t = progressMessages[language];
  const watch = useImportJob(added.job_id);
  const { job, state, finished } = watch;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus({ preventScroll: true }), []);

  const summary = summarizeProblems(job?.problems ?? [], language);
  const skipped = skippedLabel(summary);

  useRefreshListsWhen(finished);
  useToastWhenOver(state, job, skipped, added.library_id, added.ref, Boolean(onAddAnother));

  // The text changes with the phase only, never with the counter.
  const announced = phaseText(t.kinds.import, state, job?.done ?? 0, skipped, job?.error ?? null);

  return (
    <section aria-labelledby="progress-title" className="fade-in">
      <Heading
        ref={heading}
        version={!onAddAnother}
        verb={
          state === "failed"
            ? t.heading.failed
            : state === "cancelled"
              ? t.heading.cancelled
              : finished
                ? t.heading.imported
                : t.heading.importing
        }
        refName={added.ref}
        libraryId={added.library_id}
      />
      <Subline added={added} library={Boolean(onAddAnother)} />
      <p role="status" className="sr-only">
        {announced}
      </p>

      <Outcome
        id={added.library_id}
        watch={watch}
        skipped={skipped}
        summary={summary}
        variant={onAddAnother ? "library" : "version"}
      />
      {children}

      <Actions
        over={finished || Boolean(watch.stopped)}
        succeeded={state === "succeeded"}
        onAddAnother={onAddAnother}
        finish={finish}
      />
    </section>
  );
}
