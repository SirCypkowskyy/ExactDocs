import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { type FormEvent, type Ref, useRef, useState } from "react";
import { toast } from "sonner";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { Button } from "@/shared/ui/button";
import { FormAlert } from "@/shared/ui/form-alert";
import { PathFields, TagRules } from "@/shared/ui/path-selection";
import { LoadFailed } from "@/shared/ui/states/load-failed";
import {
  accessQueryOptions,
  refreshLibraries,
  reprocessJobsQueryOptions,
  saveSelection,
} from "../api/settings";
import { pageMessages } from "../messages/page";
import { pathsMessages } from "../messages/paths";
import { explainSettings } from "../model/explain";
import {
  draftOf,
  effectiveChange,
  type SelectionDraft,
  savedHeadline,
  saveHint,
  selectionChange,
  unhealedJob,
  validateSelection,
} from "../model/selection";
import type {
  Activity,
  JobViews,
  Problem,
  SavedSettings,
  SettingsLibrary,
} from "../model/settings";
import { AccessGate } from "./access/access-gate";
import { useReportDirty } from "./dirty";
import { RunAgain, SavedStatus } from "./paths/last-run";
import { ReprocessConfirm } from "./paths/reprocess-confirm";
import { SettingsSection } from "./settings-section";

interface Props {
  owner: string;
  repo: string;
  library: SettingsLibrary;
  Line: JobViews["Line"];
  Preview: JobViews["Preview"];
  activity: Activity;
  onStart: () => void;
}

interface SaveRowProps {
  ref: Ref<HTMLButtonElement>;
  /** Saving now would do nothing: a request is out, or nothing changed. */
  blocked: boolean;
  busy: boolean;
  hint: string;
}

function SaveRow({ ref, blocked, busy, hint }: SaveRowProps) {
  const t = useMessages(pathsMessages);
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <Button
        ref={ref}
        type="submit"
        pending={busy}
        aria-disabled={blocked}
        aria-describedby="paths-save-hint"
        className="min-w-32 aria-disabled:cursor-default"
      >
        <Save aria-hidden="true" data-icon-motion="pop" />
        {t.save}
      </Button>
      <p id="paths-save-hint" className="text-body text-muted-foreground">
        {hint}
      </p>
    </div>
  );
}

/**
 * Which files the library takes and the tags its articles get by path. Saving sends the whole
 * set and, once a version exists, re-processes every version: the warning says so first.
 */
export function PathsSection({ owner, repo, library, Line, Preview, activity, onStart }: Props) {
  const language = useLanguage();
  const t = pathsMessages[language];
  const queryClient = useQueryClient();
  const focusAfterRender = useFocusAfterRender();
  // What the server stored last; until this page saves, what the library was loaded with.
  const [stored, setStored] = useState<SavedSettings>();
  const base = stored ?? library.settings;
  // Only what the person typed is state; untouched, the form shows what is stored.
  const [edits, setEdits] = useState<SelectionDraft>();
  const draft = edits ?? draftOf(base);
  const [showRuleErrors, setShowRuleErrors] = useState(false);
  const [errors, setErrors] = useState<{ paths?: string; tags?: string }>({});
  const [problem, setProblem] = useState<Problem>();
  const [confirming, setConfirming] = useState(false);
  // What the open warning is about; kept while it closes, after the form has been reset.
  const [warned, setWarned] = useState(() => effectiveChange("paths", null));
  const save = useRef<HTMLButtonElement>(null);
  // Where focus goes once the warning closes: back to Save, or to what the server refused.
  const after = useRef<() => HTMLElement | null | undefined>(() => save.current);

  const jobs = useQuery(reprocessJobsQueryOptions(owner, repo));
  const access = useQuery(accessQueryOptions(owner, repo));
  const failed = unhealedJob(jobs.data);

  const change = selectionChange(base, draft);
  useReportDirty("paths", change !== null);
  const refs = library.versions.map((v) => v.ref);
  const current = activity.by === "paths";

  const mutation = useMutation({
    mutationFn: (settings: SelectionDraft) => saveSelection(owner, repo, settings),
    onSuccess: (data) => {
      setStored(data);
      toast.success(t.savedToast, { description: savedHeadline(data, language) });
      setEdits(undefined);
      setShowRuleErrors(false);
      setProblem(undefined);
      after.current = () => document.getElementById("paths-status");
      // Without the warning (Run again, or no version yet) nothing closes to move focus: do it here.
      if (!confirming) focusAfterRender(after.current);
      setConfirming(false);
      refreshLibraries(queryClient);
    },
    onError: (error) => {
      const p = explainSettings(error, language);
      if (p.field === "paths" || p.field === "tags") {
        setErrors({ [p.field]: p.message });
        after.current = () => document.getElementById(p.field === "paths" ? "include" : "add-rule");
      } else {
        setProblem(p);
        after.current = () => save.current;
      }
      if (!confirming) focusAfterRender(after.current);
      setConfirming(false);
    },
  });

  const edit = (patch: Partial<SelectionDraft>) => {
    setEdits({ ...draft, ...patch });
    setErrors((e) => ({
      ...(patch.rules ? {} : { tags: e.tags }),
      ...(patch.include !== undefined || patch.exclude !== undefined ? {} : { paths: e.paths }),
    }));
  };

  function submit(event: FormEvent) {
    event.preventDefault();
    if (mutation.isPending || change === null) return;
    const found = validateSelection(draft, language);
    setProblem(undefined);
    setErrors(found.paths ? { paths: found.paths } : {});
    setShowRuleErrors(true);
    if (found.paths) {
      focusAfterRender(() => document.getElementById("include"));
      return;
    }
    if (found.badRule) {
      const key = found.badRule.key;
      focusAfterRender(() => document.getElementById(`rule-path-${key}`));
      return;
    }
    onStart();
    mutation.reset();
    // With no version yet nothing is re-processed: there is nothing to warn about.
    if (refs.length === 0) mutation.mutate(draft);
    else {
      setWarned(effectiveChange(change, jobs.data));
      setConfirming(true);
    }
  }

  const shown = current && mutation.isSuccess ? mutation.data : undefined;
  const shownProblem = current ? problem : undefined;

  return (
    <SettingsSection
      id="paths"
      title={pageMessages[language].sections.paths}
      description={t.description}
    >
      <form onSubmit={submit} noValidate className="flex flex-col gap-6">
        <PathFields
          include={draft.include}
          exclude={draft.exclude}
          error={errors.paths}
          onInclude={(include) => edit({ include })}
          onExclude={(exclude) => edit({ exclude })}
        />
        <AccessGate access={access}>
          {access.data?.private ? (
            <p className="text-body text-muted-foreground">{t.privatePreview}</p>
          ) : (
            <Preview
              url={library.source_url}
              version={library.default_version}
              include={draft.include}
              exclude={draft.exclude}
            />
          )}
        </AccessGate>
        <TagRules
          rules={draft.rules}
          showErrors={showRuleErrors}
          error={errors.tags}
          onChange={(rules) => edit({ rules })}
        />
        {jobs.isLoadingError && <LoadFailed query={jobs}>{t.jobsFailed}</LoadFailed>}
        <div>
          <FormAlert id="paths-alert" {...shownProblem} />
          <SaveRow
            ref={save}
            blocked={mutation.isPending || change === null}
            busy={mutation.isPending && !confirming}
            hint={saveHint(change, refs.length, language)}
          />
        </div>
      </form>
      <SavedStatus saved={shown} Line={Line} />
      {failed && (
        <RunAgain
          job={failed}
          Line={Line}
          // The line of a job this page started is on screen already.
          lineShown={shown?.job_id === failed.id}
          pending={mutation.isPending}
          onRun={() => {
            onStart();
            setProblem(undefined);
            mutation.reset();
            mutation.mutate(draftOf(base));
          }}
        />
      )}
      <ReprocessConfirm
        open={confirming}
        onOpenChange={setConfirming}
        change={warned.change}
        afterFailure={warned.afterFailure}
        refs={refs}
        pending={mutation.isPending}
        onConfirm={() => {
          after.current = () => save.current;
          mutation.mutate(draft);
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          after.current()?.focus();
        }}
      />
    </SettingsSection>
  );
}
