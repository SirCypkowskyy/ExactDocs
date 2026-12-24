import { useQuery } from "@tanstack/react-query";
import { Cpu, Layers, Server, Sparkles } from "lucide-react";
import { card } from "@/shared/config/recipes";
import { aiProvidersQueryOptions, aiRolesQueryOptions } from "@/shared/lib/ai-queries";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { absoluteTime } from "@/shared/lib/time";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { cn } from "@/shared/lib/utils";
import { StateBadge } from "@/shared/ui/data-table/cells";
import { Meter } from "@/shared/ui/meter";
import { EmptyState, Page, PageHeader, Section } from "@/shared/ui/page";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import { embeddingProgressQueryOptions } from "../api/ai";
import { messages } from "../messages";
import { explainAiError, percent, type SpaceProgress } from "../model/ai";
import { ModesSection } from "./mode-settings";
import { ProviderCard } from "./providers/provider-card";
import { RoleList } from "./providers/role-list";
import { stateMessages } from "./states/messages";
import { Problem } from "./states/problems";
import { CardSkeleton, RolesSkeleton } from "./states/skeletons";
import { UsageSection } from "./usage-table";

/** The instance's AI: providers and roles, embedding progress and spend (admins). */
export function AiPage() {
  const t = useMessages(messages);
  const title = usePageTitle(t.page.title);
  return (
    <Page>
      <PageHeader
        title={t.page.title}
        icon={<Cpu />}
        headingRef={title}
        description={t.page.description}
      />
      <div className="flex flex-col gap-12">
        <div className="grid items-start gap-12 lg:grid-cols-2 lg:gap-8">
          <ProvidersSection />
          <EmbeddingSection />
        </div>
        <ModesSection />
        <UsageSection />
      </div>
    </Page>
  );
}

function ProvidersSection() {
  const t = useMessages(messages);
  const { load } = useMessages(stateMessages);
  const language = useLanguage();
  const providers = useQuery(aiProvidersQueryOptions());
  const roles = useQuery(aiRolesQueryOptions());
  return (
    <Section
      id="providers"
      icon={<Server />}
      title={t.providers.title}
      description={t.providers.description}
    >
      <OutOfDate query={roles.isRefetchError ? roles : providers} />
      <div className="flex flex-col gap-4">
        {roles.data ? (
          <RoleList roles={roles.data} />
        ) : roles.isError ? (
          <Problem cause={roles.error} onRetry={roles.refetch}>
            {load.roles} {explainAiError(roles.error, language)}
          </Problem>
        ) : (
          <RolesSkeleton />
        )}
        {providers.isPending ? (
          <CardSkeleton label={t.providers.loading} />
        ) : providers.isLoadingError ? (
          <Problem cause={providers.error} onRetry={providers.refetch}>
            {load.providers} {explainAiError(providers.error, language)}
          </Problem>
        ) : providers.data.length === 0 ? (
          <EmptyState icon={<Sparkles aria-hidden="true" />} title={t.providers.noneTitle}>
            {t.providers.none}
          </EmptyState>
        ) : (
          <ul className="flex flex-col gap-3">
            {providers.data.map((p) => (
              <ProviderCard key={p.name} provider={p} />
            ))}
          </ul>
        )}
      </div>
    </Section>
  );
}

function EmbeddingSection() {
  const t = useMessages(messages);
  const { load } = useMessages(stateMessages);
  const language = useLanguage();
  const progress = useQuery(embeddingProgressQueryOptions());
  return (
    <Section
      id="embedding"
      icon={<Layers />}
      title={t.embedding.title}
      description={t.embedding.description}
    >
      <OutOfDate query={progress} />
      {progress.isPending ? (
        <CardSkeleton label={t.embedding.loading} />
      ) : progress.isLoadingError ? (
        <Problem cause={progress.error} onRetry={progress.refetch}>
          {load.embedding} {explainAiError(progress.error, language)}
        </Problem>
      ) : (
        <div className="flex flex-col gap-4">
          <p className="text-body">
            {t.embedding.model}{" "}
            {progress.data.model ? (
              <span className="font-mono text-small">{progress.data.model}</span>
            ) : (
              <span className="text-muted-foreground">{t.embedding.noModel}</span>
            )}
          </p>
          {progress.data.spaces.length === 0 ? (
            <EmptyState title={t.embedding.emptyTitle}>{t.embedding.empty}</EmptyState>
          ) : (
            <ul className="flex flex-col gap-3">
              {progress.data.spaces.map((s) => (
                <SpaceRow key={s.id} space={s} />
              ))}
            </ul>
          )}
        </div>
      )}
    </Section>
  );
}

function SpaceRow({ space: s }: { space: SpaceProgress }) {
  const t = useMessages(messages);
  const language = useLanguage();
  const done = percent(s.chunks_embedded, s.chunks);
  const name = t.embedding.space(s.id, s.model);
  return (
    <li className={cn(card, "p-4")}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5">
        <h3 className="font-mono text-body font-semibold [overflow-wrap:anywhere]">{name}</h3>
        {s.state === "active" ? (
          <StateBadge state="succeeded" label={t.embedding.searched} />
        ) : (
          <StateBadge state="running" label={t.embedding.building} />
        )}
      </div>
      <p className="mt-1 text-small text-muted-foreground">
        {s.current ? t.embedding.current : t.embedding.retiring} · {s.profile_kind} ·{" "}
        {t.embedding.dimensions(s.dimensions)} ·{" "}
        {t.embedding.created(absoluteTime(s.created_at, language))}
      </p>
      <Meter value={done} label={t.embedding.progressLabel(name)} className="mt-3" />
      <p className="mt-2 text-body tabular-nums">
        {t.embedding.progress(done, s.chunks_embedded, s.chunks, s.versions_embedded, s.versions)}
      </p>
    </li>
  );
}
