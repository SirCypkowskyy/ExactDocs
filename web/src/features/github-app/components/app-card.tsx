import { Building2, ExternalLink, Plug, UserRound } from "lucide-react";
import type { ReactNode } from "react";
import { card } from "@/shared/config/recipes";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import type { GitHubApp } from "../api/github-app";
import { GITHUB_DOT_COM } from "../constants";
import { messages } from "../messages";

function Name({ app }: { app: GitHubApp }) {
  const t = useMessages(messages).app;
  if (!app.page) return app.name;
  return (
    <a
      href={app.page}
      target="_blank"
      rel="noopener noreferrer"
      className="rounded-sm underline underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {app.name}
      <ExternalLink
        aria-hidden="true"
        data-icon-motion="out"
        className="ml-1 inline size-3.5 align-[-0.125em]"
      />
      <span className="sr-only"> {t.newTab}</span>
    </a>
  );
}

/** One app, under the account whose repositories it reads; `children`: those repositories. */
export function AppCard({
  app,
  action,
  children,
}: {
  app: GitHubApp;
  action?: ReactNode;
  children: ReactNode;
}) {
  const t = useMessages(messages).app;
  const Icon = app.organization == null ? Plug : app.organization ? Building2 : UserRound;
  const elsewhere = app.base_url && new URL(app.base_url).origin !== new URL(GITHUB_DOT_COM).origin;
  return (
    <li className={cn(card, "p-4")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <Icon aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
          <div className="min-w-0 [overflow-wrap:anywhere]">
            <h3 className="font-semibold">{app.owner ?? app.name ?? app.client_id}</h3>
            <p className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-small text-muted-foreground">
              {app.owner && <Name app={app} />}
              {(app.owner || app.name) && (
                <span>
                  {t.clientId} <span className="font-mono">{app.client_id}</span>
                </span>
              )}
              {elsewhere && <span>{app.base_url}</span>}
              {app.libraries > 0 && <span>{t.usedBy(app.libraries)}</span>}
            </p>
          </div>
        </div>
        {action}
      </div>
      {app.origin === "configuration" && <p className="mt-3 text-body">{t.configured}</p>}
      <div className="mt-4 border-t border-rule pt-4">{children}</div>
    </li>
  );
}
