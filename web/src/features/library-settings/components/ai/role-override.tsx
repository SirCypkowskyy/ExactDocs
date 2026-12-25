import { type AiProvider, aiLabels } from "@/shared/lib/ai-queries";
import { useLanguage } from "@/shared/lib/i18n";
import { Field } from "@/shared/ui/field";
import { SelectField } from "@/shared/ui/select-field";
import { retrievalMessages } from "../../messages/retrieval";
import { type OverridableRole, profileOptions, type RetrievalDraft } from "../../model/retrieval";

export function RoleOverride({
  role,
  value,
  providers,
  error,
  onChange,
}: {
  role: OverridableRole;
  value: RetrievalDraft[OverridableRole];
  providers: readonly AiProvider[] | undefined;
  error: string | undefined;
  onChange: (value: RetrievalDraft[OverridableRole]) => void;
}) {
  const language = useLanguage();
  const t = retrievalMessages[language];
  const label = aiLabels[language].roles[role];
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <SelectField
        id={`ai-${role}-profile`}
        label={t.profile(label)}
        hint={role === "reranker" ? t.rerankerProfileHint : undefined}
        value={value.profile}
        // Until the profiles are read only the stored one is offered, never marked missing.
        disabled={providers === undefined}
        onChange={(e) => onChange({ profile: e.target.value, model: value.model })}
      >
        <option value="">{role === "judge" ? t.instanceProfileJudge : t.instanceProfile}</option>
        {profileOptions(providers, value.profile, language).map((p) => (
          <option key={p.value} value={p.value}>
            {p.value}
            {p.note}
          </option>
        ))}
      </SelectField>
      {value.profile ? (
        <Field
          id={`ai-${role}`}
          label={t.model(label)}
          autoComplete="off"
          value={value.model}
          error={error}
          onChange={(e) => onChange({ profile: value.profile, model: e.target.value })}
        />
      ) : null}
    </div>
  );
}
