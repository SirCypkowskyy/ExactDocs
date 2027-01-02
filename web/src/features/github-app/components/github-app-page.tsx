import { useQuery } from "@tanstack/react-query";
import { CircleAlert, Plug } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { gitHubAppsQueryOptions } from "@/shared/lib/github-app/queries";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { Button } from "@/shared/ui/button";
import { FormAlert } from "@/shared/ui/form-alert";
import { Page, PageHeader, Section } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { LoadFailed } from "@/shared/ui/states/load-failed";
import type { GitHubApp } from "../api/github-app";
import { RETURN_PATH } from "../constants";
import { useSetupReturn } from "../hooks/use-setup-return";
import { messages } from "../messages";
import { explainReturn } from "../model/app";
import { groupApps, hasTwin } from "../model/app-list";
import type { SetupReturn } from "../model/setup-return";
import { AppCard } from "./app-card";
import { RepositoriesOfApp } from "./app-repositories";
import { CreateForm } from "./create-form";
import { ExistingForm } from "./existing-form";
import { RemoveButton, RemoveDialog } from "./remove-app";

function Unreadable({ app, onRemove }: { app: GitHubApp; onRemove: (app: GitHubApp) => void }) {
  const t = useMessages(messages).unreadable;
  return (
    <li className="rounded-md bg-destructive-soft px-4 py-3 text-body text-destructive-ink">
      <h3 className="flex items-start gap-2 font-medium">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <span className="min-w-0 [overflow-wrap:anywhere]">{t.title(app.client_id)}</span>
      </h3>
      <p className="mt-1 max-w-[68ch]">{t.body}</p>
      <div className="mt-3">
        <RemoveButton app={app} onClick={() => onRemove(app)} />
      </div>
    </li>
  );
}

/** The two ways to connect an app: let GitHub create it, or give the details of one. */
function Ways({ onConnected }: { onConnected: () => void }) {
  const t = useMessages(messages);
  return (
    <>
      <Section id="create" title={t.create.title} description={t.create.description}>
        <CreateForm label={t.create.title} returnPath={RETURN_PATH} />
      </Section>
      <Section id="existing" title={t.existing.title} description={t.existing.description}>
        <ExistingForm label={t.existing.title} onConnected={onConnected} />
      </Section>
    </>
  );
}

/** The instance's apps by kind of account; "Connect another app" opens the two ways below them. */
function Connected({
  apps,
  adding,
  onAdding,
  onRemove,
  onAddRepository,
  children,
}: {
  apps: readonly GitHubApp[];
  adding: boolean;
  onAdding: (adding: boolean) => void;
  onRemove: (app: GitHubApp) => void;
  onAddRepository: (url: string, isPrivate: boolean) => void;
  children: ReactNode;
}) {
  const t = useMessages(messages);
  const groups = groupApps(apps);
  return (
    <>
      {groups.map((group) => (
        <Section
          key={group.name}
          id={`apps-${group.name}`}
          title={groups.length === 1 && group.name === "other" ? t.app.title : t.groups[group.name]}
        >
          <ul className="flex flex-col gap-4">
            {group.apps.map((app) => {
              if (app.unreadable) {
                return <Unreadable key={app.client_id} app={app} onRemove={onRemove} />;
              }
              return (
                <AppCard
                  key={app.client_id}
                  app={app}
                  action={
                    app.origin === "web_ui" && (
                      <RemoveButton app={app} onClick={() => onRemove(app)} />
                    )
                  }
                >
                  <RepositoriesOfApp app={app} twin={hasTwin(app, apps)} onAdd={onAddRepository} />
                </AppCard>
              );
            })}
          </ul>
        </Section>
      ))}
      <div>
        <Button variant="outline" aria-expanded={adding} onClick={() => onAdding(!adding)}>
          {adding ? t.app.close : t.app.another}
        </Button>
        <p className="mt-2 max-w-[68ch] text-small text-muted-foreground">{t.app.anotherHint}</p>
      </div>
      {adding && children}
    </>
  );
}

/**
 * The instance's GitHub Apps, for its admins: connect or remove them. GitHub sends the
 * browser back here (`returned`) after it created an app.
 */
export function GitHubAppPage({
  returned = {},
  onReturnTaken,
  onAddRepository,
}: {
  returned?: Partial<SetupReturn>;
  /** Take the answer out of the address: it works once, and is nobody's business afterwards. */
  onReturnTaken: () => void;
  /** The add-library form is about to open for a repository: its address. */
  onAddRepository: (url: string, isPrivate: boolean) => void;
}) {
  const language = useLanguage();
  const t = messages[language];
  const heading = usePageTitle(t.page.title);
  const apps = useQuery(gitHubAppsQueryOptions());
  const [adding, setAdding] = useState(false);
  /** The app of the dialog, and the dialog's number: each time it is a new one. */
  const [removing, setRemoving] = useState<{ app: GitHubApp; turn: number }>();

  /** What was on the screen is gone, and the button with it: start again from the title. */
  function changed() {
    setAdding(false);
    heading.current?.focus();
  }
  const finish = useSetupReturn(returned, onReturnTaken);
  const { isSuccess: returnedWithApp, reset: forgetReturn } = finish;
  useEffect(() => {
    if (returnedWithApp) heading.current?.focus();
  }, [returnedWithApp, heading]);
  const found = apps.data?.apps;
  const ways = (
    <Ways
      onConnected={() => {
        forgetReturn();
        changed();
      }}
    />
  );

  return (
    <Page>
      <PageHeader
        title={t.page.title}
        icon={<Plug />}
        headingRef={heading}
        description={t.page.description}
      />
      <FormAlert
        id="return-alert"
        message={finish.isError ? explainReturn(finish.error, language) : undefined}
        cause={finish.error}
      />
      <p role="status" className="text-body text-muted-foreground empty:hidden">
        {finish.isPending && t.page.finishing}
      </p>
      {apps.isPending && <Skeleton className="h-40 w-full" aria-label={t.page.loading} />}
      {apps.isError && !found && <LoadFailed query={apps}>{t.page.loadFailed}</LoadFailed>}
      {found && !finish.isPending && (
        <div className="flex flex-col gap-10">
          {found.length > 0 ? (
            <Connected
              apps={found}
              adding={adding}
              onAdding={setAdding}
              onRemove={(app) => setRemoving({ app, turn: (removing?.turn ?? 0) + 1 })}
              onAddRepository={onAddRepository}
            >
              {ways}
            </Connected>
          ) : (
            ways
          )}
        </div>
      )}
      {removing && <RemoveDialog key={removing.turn} app={removing.app} onRemoved={changed} />}
    </Page>
  );
}
