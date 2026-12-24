import type { UseQueryResult } from "@tanstack/react-query";
import { Fragment } from "react";
import { THINKING_LEVELS } from "@/shared/config/ai-queries";
import {
  type AiProvider,
  type AiRole,
  aiLabels,
  type ThinkingLevel,
} from "@/shared/lib/ai-queries";
import { useLanguage } from "@/shared/lib/i18n";
import { Field } from "@/shared/ui/field";
import { SelectField } from "@/shared/ui/select-field";
import { LoadFailed } from "@/shared/ui/states/load-failed";
import {
  MAX_TOP_N,
  OVERRIDABLE,
  REPO_GUIDANCE,
  RERANK_WITH,
  THINKING_ROLES,
} from "../../constants";
import { retrievalMessages } from "../../messages/retrieval";
import { explainProfilesError } from "../../model/explain";
import {
  ceilingHint,
  type DraftErrors,
  instanceThinking,
  type LibraryRetrieval,
  type RepoGuidance,
  type RerankWith,
  type RetrievalDraft,
} from "../../model/retrieval";
import { RoleOverride } from "./role-override";

/** The models, reranking and spend limits: all of them state of the form around them. */
export function AdvancedFields({
  r,
  roles,
  providers,
  draft,
  errors,
  off,
  edit,
}: {
  r: LibraryRetrieval;
  /** The instance's roles, for the level a library without its own uses; undefined until read. */
  roles: readonly AiRole[] | undefined;
  /** The profiles an override may name. */
  providers: UseQueryResult<readonly AiProvider[]>;
  draft: RetrievalDraft;
  errors: DraftErrors;
  /** The library uses no AI: only the spend limits can be edited. */
  off: boolean;
  edit: (patch: Partial<RetrievalDraft>) => void;
}) {
  const language = useLanguage();
  const t = retrievalMessages[language];
  const ai = aiLabels[language];
  return (
    <div className="flex flex-col gap-5 border-t border-rule p-4">
      {/* A legend is no flex item: the fieldset stays a block and the fields get their own box. */}
      <fieldset disabled={off} className="disabled:opacity-60">
        <legend className="mb-1 text-body font-medium">{t.models}</legend>
        <p className="text-body text-muted-foreground">{t.modelsNote}</p>
        <div className="mt-5 flex flex-col gap-5">
          {providers.isLoadingError ? (
            <LoadFailed query={providers}>
              {explainProfilesError(providers.error, language)}
            </LoadFailed>
          ) : providers.isPending ? (
            <p className="text-body text-muted-foreground">{t.loadingProfiles}</p>
          ) : null}
          {OVERRIDABLE.map((role) => {
            const thinking = THINKING_ROLES.find(([r]) => r === role);
            return (
              <Fragment key={role}>
                <RoleOverride
                  role={role}
                  value={draft[role]}
                  providers={providers.data}
                  error={errors[role]}
                  onChange={(value) => edit({ [role]: value })}
                />
                {thinking && (
                  <SelectField
                    id={`ai-${thinking[1]}`}
                    label={t.thinking(ai.roles[thinking[0]])}
                    value={draft[thinking[1]]}
                    hint={ai.thinkingHint}
                    onChange={(e) => edit({ [thinking[1]]: e.target.value as "" | ThinkingLevel })}
                  >
                    <option value="">
                      {instanceThinking(thinking[0], roles, (l) => ai.thinking[l], language)}
                    </option>
                    {THINKING_LEVELS.map((level) => (
                      <option key={level} value={level}>
                        {ai.thinking[level]}
                      </option>
                    ))}
                  </SelectField>
                )}
              </Fragment>
            );
          })}
          <Field
            id="ai-rerankTopN"
            label={t.rerankTopN}
            inputMode="numeric"
            value={draft.rerankTopN}
            placeholder={String(r.effective_rerank_top_n)}
            error={errors.rerankTopN}
            hint={t.rerankTopNHint(MAX_TOP_N)}
            onChange={(e) => edit({ rerankTopN: e.target.value })}
          />
          <SelectField
            id="ai-rerankWith"
            label={t.rerankWith}
            value={draft.rerankWith}
            hint={t.rerankWithHint}
            onChange={(e) => edit({ rerankWith: e.target.value as "" | RerankWith })}
          >
            <option value="">{t.instanceChoice(t.rerankWithLabel[r.instance_rerank_with])}</option>
            {RERANK_WITH.map((value) => (
              <option key={value} value={value}>
                {t.rerankWithLabel[value]}
              </option>
            ))}
          </SelectField>
        </div>
      </fieldset>
      <SelectField
        id="ai-repoGuidance"
        label={t.repoGuidance}
        value={draft.repoGuidance}
        disabled={off}
        hint={t.guidanceHint(t.guidance[draft.repoGuidance]?.hint ?? "")}
        onChange={(e) => edit({ repoGuidance: e.target.value as RepoGuidance })}
      >
        {REPO_GUIDANCE.map((g) => (
          <option key={g} value={g}>
            {t.guidance[g].label}
          </option>
        ))}
      </SelectField>
      <fieldset>
        <legend className="mb-1 text-body font-medium">{t.spendLimits}</legend>
        <p className="text-body text-muted-foreground">{t.spendNote}</p>
        <div className="mt-5 grid gap-5 sm:grid-cols-2">
          <Field
            id="ai-dailyUsd"
            label={t.dailyUsd}
            inputMode="decimal"
            value={draft.dailyUsd}
            error={errors.dailyUsd}
            hint={ceilingHint(r.budget_ceilings, "daily_usd", "USD", r.budgets, language)}
            onChange={(e) => edit({ dailyUsd: e.target.value })}
          />
          <Field
            id="ai-monthlyUsd"
            label={t.monthlyUsd}
            inputMode="decimal"
            value={draft.monthlyUsd}
            error={errors.monthlyUsd}
            hint={ceilingHint(r.budget_ceilings, "monthly_usd", "USD", r.budgets, language)}
            onChange={(e) => edit({ monthlyUsd: e.target.value })}
          />
          <Field
            id="ai-dailyTokens"
            label={t.dailyTokens}
            inputMode="numeric"
            value={draft.dailyTokens}
            error={errors.dailyTokens}
            hint={ceilingHint(r.budget_ceilings, "daily_tokens", "tokens", r.budgets, language)}
            onChange={(e) => edit({ dailyTokens: e.target.value })}
          />
          <Field
            id="ai-monthlyTokens"
            label={t.monthlyTokens}
            inputMode="numeric"
            value={draft.monthlyTokens}
            error={errors.monthlyTokens}
            hint={ceilingHint(r.budget_ceilings, "monthly_tokens", "tokens", r.budgets, language)}
            onChange={(e) => edit({ monthlyTokens: e.target.value })}
          />
        </div>
      </fieldset>
    </div>
  );
}
