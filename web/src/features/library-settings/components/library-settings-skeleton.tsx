import { useParams } from "@tanstack/react-router";
import { Plus, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { messages } from "@/shared/ui/messages";
import { Page, PageHeader } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { MAX_DESCRIPTION, SECTIONS } from "../constants";
import { accessMessages } from "../messages/access";
import { pageMessages } from "../messages/page";
import { pathsMessages } from "../messages/paths";
import { retrievalMessages } from "../messages/retrieval";
import { syncMessages } from "../messages/sync";
import { versionsMessages } from "../messages/versions";
import type { SectionId } from "../model/sections";
import { SettingsBreadcrumb, SharingLinks } from "./library-settings-page";
import { SettingsSection } from "./settings-section";

/** A field's label and hint, with a bar where its value will be. */
const field = (label: string, tall = false, hint?: string) => (
  <div key={label} className="flex flex-col gap-1.5">
    <p className="text-body font-medium">{label}</p>
    <Skeleton className={tall ? "h-24 w-full" : "h-11 w-full fine:h-9"} />
    {hint && <p className="text-small text-muted-foreground">{hint}</p>}
  </div>
);

const button = (width = "w-32") => <Skeleton className={`h-11 fine:h-9 ${width}`} />;

/**
 * The settings page while the library loads (the route's `pendingComponent`, after 150 ms): the
 * final layout, the words and links that never change already in place, grey bars where the values
 * will be.
 */
export function LibrarySettingsSkeleton() {
  const t = useMessages(pageMessages);
  const paths = useMessages(pathsMessages);
  const versions = useMessages(versionsMessages);
  const retrieval = useMessages(retrievalMessages);
  const { paths: boxes } = useMessages(messages);
  const sync = useMessages(syncMessages);
  const access = useMessages(accessMessages);
  const { owner = "", repo = "" } = useParams({ strict: false }) as Record<string, string>;
  const body: Record<SectionId, [ReactNode, ReactNode]> = {
    details: [
      t.details.description,
      <div key="details" className="flex flex-col gap-5">
        {field(t.details.titleLabel, false, t.details.titleHint)}
        {field(t.details.descriptionLabel, true, t.details.descriptionHint(MAX_DESCRIPTION))}
        {button()}
      </div>,
    ],
    paths: [
      paths.description,
      <div key="paths" className="flex flex-col gap-5">
        {field(boxes.include, true)}
        {field(boxes.exclude, true)}
        {button()}
      </div>,
    ],
    versions: [
      versions.description,
      <div key="versions" className="flex flex-col gap-4">
        <Button variant="outline" className="self-start">
          <Plus aria-hidden="true" />
          {versions.add}
        </Button>
        <Skeleton className="h-11 w-full max-w-md fine:h-9" />
        <Skeleton className="h-48 w-full rounded-lg" />
      </div>,
    ],
    access: [access.description, <Skeleton key="access" className="h-5 w-64" />],
    ai: [
      retrieval.description,
      <div key="ai" className="flex flex-col gap-3">
        <Skeleton className="h-28 w-full rounded-lg" />
        {field(retrieval.mode)}
      </div>,
    ],
    sync: [
      sync.description,
      <Button key="sync" variant="outline" className="min-w-32">
        <RefreshCw aria-hidden="true" />
        {sync.syncNow}
      </Button>,
    ],
    sharing: [t.sharing.description, <SharingLinks key="sharing" owner={owner} repo={repo} />],
    danger: [t.danger.description, <Skeleton key="danger" className="h-32 w-full rounded-lg" />],
  };
  return (
    <Page className="pending-in" aria-busy="true">
      <PageHeader
        title={
          <>
            <span className="sr-only">{t.settings}</span>
            <Skeleton className="mt-1 h-7 w-56" />
          </>
        }
        mark={<Skeleton className="size-9 rounded-md" />}
        description={t.description}
        above={<SettingsBreadcrumb owner={owner} repo={repo} id={`/${owner}/${repo}`} />}
      />
      <p role="status" className="sr-only">
        {t.loading}
      </p>
      <div className="lg:grid lg:grid-cols-[11rem_minmax(0,1fr)] lg:gap-12">
        <ul aria-hidden="true" className="hidden space-y-0.5 lg:block">
          {SECTIONS.map(([id, key]) => (
            <li
              key={id}
              className="flex min-h-8 items-center px-2.5 text-body text-muted-foreground"
            >
              {t.sections[key]}
            </li>
          ))}
        </ul>
        {/* Real controls, but nothing to press until the library is here. */}
        <div inert>
          {SECTIONS.map(([id, key]) => (
            <SettingsSection key={id} id={key} title={t.sections[key]} description={body[key][0]}>
              {body[key][1]}
            </SettingsSection>
          ))}
        </div>
      </div>
    </Page>
  );
}
