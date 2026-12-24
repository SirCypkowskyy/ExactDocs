import { type UseQueryResult, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { pill, pillTone } from "@/shared/config/recipes";
import {
  type AiProvider,
  type AiRole,
  aiProvidersQueryOptions,
  aiRolesQueryOptions,
} from "@/shared/lib/ai-queries";
import { useLanguage } from "@/shared/lib/i18n";
import type { RetrievalMode } from "@/shared/lib/retrieval-modes";
import { cn } from "@/shared/lib/utils";
import { FormAlert } from "@/shared/ui/form-alert";
import { ModePicker } from "@/shared/ui/mode-picker";
import { Skeleton } from "@/shared/ui/skeleton";
import { failureReason } from "@/shared/ui/states/failure";
import { LoadFailed } from "@/shared/ui/states/load-failed";
import { libraryRetrievalQueryOptions, saveLibraryRetrieval } from "../api/retrieval";
import { pageMessages } from "../messages/page";
import { retrievalMessages } from "../messages/retrieval";
import { explainRetrievalSave } from "../model/explain";
import {
  bodyOf,
  type DraftErrors,
  type LibraryRetrieval,
  type RetrievalDraft,
  retrievalDraftOf,
  sameDraft,
  validateRetrieval,
} from "../model/retrieval";
import type { Activity, Problem } from "../model/settings";
import { AdvancedFields } from "./ai/advanced-fields";
import { PipelineSummary } from "./ai/pipeline-summary";
import { useReportDirty } from "./dirty";
import { SaveRow } from "./save-row";
import { SettingsSection } from "./settings-section";

interface Props {
  owner: string;
  repo: string;
  activity: Activity;
  onStart: () => void;
}

/** Which pipeline answers for the library, and the settings that choose it (admins). */
export function AiSection({ owner, repo, activity, onStart }: Props) {
  const language = useLanguage();
  const t = retrievalMessages[language];
  const retrieval = useQuery(libraryRetrievalQueryOptions(owner, repo));
  const providers = useQuery(aiProvidersQueryOptions());
  const roles = useQuery(aiRolesQueryOptions());
  return (
    <SettingsSection id="ai" title={pageMessages[language].sections.ai} description={t.description}>
      {retrieval.data ? (
        <>
          <PipelineSummary r={retrieval.data} roles={roles.data} />
          <AiForm
            owner={owner}
            repo={repo}
            r={retrieval.data}
            roles={roles.data}
            providers={providers}
            activity={activity}
            onStart={onStart}
          />
        </>
      ) : retrieval.isError ? (
        <LoadFailed query={retrieval}>
          {t.loadFailed} {failureReason(retrieval.error, language)}
        </LoadFailed>
      ) : (
        <div role="status" aria-label={t.loading} className="pending-in flex flex-col gap-3">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-11 w-full" />
        </div>
      )}
    </SettingsSection>
  );
}

/** Anything set beyond the instance's defaults: the advanced controls start open then. */
function isCustomised(d: RetrievalDraft): boolean {
  return Boolean(
    d.llm.profile ||
      d.judge.profile ||
      d.reranker.profile ||
      d.rerankTopN ||
      d.rerankWith ||
      d.dailyUsd ||
      d.monthlyUsd ||
      d.dailyTokens ||
      d.monthlyTokens,
  );
}

interface FormProps {
  owner: string;
  repo: string;
  r: LibraryRetrieval;
  /** The instance's roles, for the level a library without its own uses; undefined until read. */
  roles: readonly AiRole[] | undefined;
  /** The profiles an override may name. */
  providers: UseQueryResult<readonly AiProvider[]>;
  activity: Activity;
  onStart: () => void;
}

function AiForm({ owner, repo, r, roles, providers, activity, onStart }: FormProps) {
  const language = useLanguage();
  const t = retrievalMessages[language];
  const queryClient = useQueryClient();
  const saved = retrievalDraftOf(r);
  const [draft, setDraft] = useState<RetrievalDraft>(saved);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [problem, setProblem] = useState<Problem>();
  const [done, setDone] = useState(false);
  const unchanged = sameDraft(saved, draft);
  useReportDirty("ai", !unchanged);

  const save = useMutation({
    mutationFn: () => saveLibraryRetrieval(owner, repo, bodyOf(draft)),
    onSuccess: (data) => {
      // The fields show what was stored: the server may have normalised it.
      setDraft(retrievalDraftOf(data));
      setDone(true);
      toast.success(t.savedToast);
      setProblem(undefined);
      queryClient.setQueryData(libraryRetrievalQueryOptions(owner, repo).queryKey, data);
    },
    onError: (error) => {
      const p = explainRetrievalSave(error, language);
      if (p.field === "mode") {
        setErrors({ mode: p.message });
        document.getElementById("ai-mode")?.focus();
      } else {
        setProblem(p);
      }
    },
  });

  function edit(patch: Partial<RetrievalDraft>) {
    setDraft((d) => ({ ...d, ...patch }));
    setDone(false);
    setErrors((e) => {
      const next = { ...e };
      for (const key of Object.keys(patch)) delete next[key as keyof DraftErrors];
      return next;
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (save.isPending || unchanged) return;
    const found = validateRetrieval(draft, r.budget_ceilings, r.budgets, language);
    setErrors(found);
    setProblem(undefined);
    const first = Object.keys(found)[0];
    if (first) {
      document.getElementById(`ai-${first}`)?.focus();
      return;
    }
    onStart();
    save.mutate();
  }

  const off = !draft.aiEnabled;
  const customised = isCustomised(saved);
  const [advanced, setAdvanced] = useState(customised);
  const failedAdvanced = Object.keys(errors).some((k) => k !== "mode");
  return (
    <form onSubmit={submit} noValidate>
      <div className="flex flex-col gap-5">
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2.5 self-start text-body font-medium md:min-h-8">
          <input
            id="ai-aiEnabled"
            type="checkbox"
            checked={draft.aiEnabled}
            onChange={(e) =>
              // Off leaves BM25 only, so a mode that needs a model goes with it.
              edit(
                e.target.checked
                  ? { aiEnabled: true }
                  : { aiEnabled: false, mode: draft.mode === "bm25" ? "bm25" : "" },
              )
            }
            className="size-4 cursor-pointer accent-primary"
          />
          {t.useAi}
        </label>
        {off && <p className="fade-in -mt-3 text-body text-muted-foreground">{t.offNote}</p>}
        <ModePicker
          id="ai-mode"
          legend={t.mode}
          hint={t.modeHint}
          error={errors.mode}
          // With AI off (now, or as stored) only BM25 runs, whatever models the instance has.
          modes={
            off || !r.ai_enabled
              ? r.modes.map((m) =>
                  m.mode === "bm25"
                    ? m
                    : { ...m, available: false, missing_roles: [], vector_store: true },
                )
              : r.modes
          }
          offReason={off ? t.aiOffReason : t.saveFirst}
          value={draft.mode as RetrievalMode | ""}
          onChange={(mode) => edit({ mode })}
          inherit={{
            label: r.instance_mode ? t.instanceDefault(t.modes[r.instance_mode]) : t.bestAvailable,
          }}
        />
        <details
          open={advanced || failedAdvanced}
          onToggle={(e) => setAdvanced(e.currentTarget.open)}
          className="group rounded-lg border border-border"
        >
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-lg px-4 text-body font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
            <ChevronRight
              aria-hidden="true"
              className="size-4 text-muted-foreground transition-transform duration-(--dur) ease-(--ease-out) group-open:rotate-90 motion-reduce:transition-none"
            />
            {t.advanced}
            {customised && (
              <span className={cn(pill, pillTone.route, "ml-auto")}>{t.customised}</span>
            )}
          </summary>
          <AdvancedFields
            r={r}
            roles={roles}
            providers={providers}
            draft={draft}
            errors={errors}
            off={off}
            edit={edit}
          />
        </details>
        <div>
          <FormAlert id="ai-alert" {...problem} />
          <SaveRow
            label={t.save}
            pending={save.isPending}
            blocked={save.isPending || unchanged}
            saved={done && unchanged && activity.by === "ai"}
          />
        </div>
      </div>
    </form>
  );
}
