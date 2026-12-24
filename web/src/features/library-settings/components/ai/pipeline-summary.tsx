import { ShieldOff } from "lucide-react";
import { type AiRole, aiLabels } from "@/shared/lib/ai-queries";
import { useLanguage } from "@/shared/lib/i18n";
import { retrievalMessages } from "../../messages/retrieval";
import {
  type LibraryRetrieval,
  modeSource,
  pipelineSteps,
  rolesInUse,
} from "../../model/retrieval";

/** The pipeline a search without `mode` runs now, step by step, and the models it uses. */
export function PipelineSummary({
  r,
  roles,
}: {
  r: LibraryRetrieval;
  roles: readonly AiRole[] | undefined;
}) {
  const language = useLanguage();
  const t = retrievalMessages[language];
  const ai = aiLabels[language];
  const used = rolesInUse(r, roles);
  return (
    <section aria-labelledby="pipeline-heading" className="mb-6 rounded-lg bg-raised p-4">
      <h3 id="pipeline-heading" className="text-body font-medium text-muted-foreground">
        {t.effectivePipeline}
      </h3>
      <p className="mt-0.5 text-section font-semibold" data-testid="effective-mode">
        {t.modes[r.effective_mode]}
      </p>
      <p className="mt-0.5 text-body text-muted-foreground">{modeSource(r, language)}</p>
      <ol className="mt-3 flex flex-wrap gap-x-2 gap-y-1 text-body [&>li:not(:last-child)]:after:ml-2 [&>li:not(:last-child)]:after:text-muted-foreground [&>li:not(:last-child)]:after:content-['→']">
        {pipelineSteps(r, language).map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      {r.ai_enabled ? (
        used.length > 0 && (
          <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-body">
            {used.map((u) => (
              <div key={u.role} className="contents">
                <dt className="text-muted-foreground">{ai.roles[u.role]}</dt>
                <dd className="[overflow-wrap:anywhere]">
                  <span className="font-mono">{u.model ?? t.configured}</span>
                  <span className="text-muted-foreground">
                    {u.from === "library" ? t.fromLibrary : t.fromInstance}
                  </span>
                </dd>
              </div>
            ))}
          </dl>
        )
      ) : (
        <p className="mt-3 flex items-start gap-2 text-body">
          <ShieldOff aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-route" />
          <span>{t.noContentSent}</span>
        </p>
      )}
    </section>
  );
}
