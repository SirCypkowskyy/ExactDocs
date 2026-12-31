import { Link } from "@tanstack/react-router";
import { BookOpen, Plus } from "lucide-react";
import { useState } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button, buttonVariants } from "@/shared/ui/button";
import { InstallLink } from "@/shared/ui/github-app/install-link";
import { Skeleton } from "@/shared/ui/skeleton";
import type { AppRepositories, GitHubApp } from "../api/github-app";
import { gitHubButton, REPOSITORIES_SHOWN } from "../constants";
import { useAppRepositories } from "../hooks/use-app-repositories";
import { repositoryMessages } from "../messages/repositories";
import { explainApp } from "../model/app";

type Installation = AppRepositories["installations"][number];
type Repository = Installation["repositories"][number];

/** One repository: the library it is, or the way to make it one. */
function Row({
  repository,
  onAdd,
}: {
  repository: Repository;
  onAdd: (url: string, isPrivate: boolean) => void;
}) {
  const t = useMessages(repositoryMessages).repositories;
  const { name, url, library, private: isPrivate } = repository;
  const [, owner = "", repo = ""] = (library ?? "").split("/");
  const action = buttonVariants({ variant: "ghost", size: "sm" });
  const about = <span className="sr-only">{name}</span>;
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 px-3 py-1.5">
      <span className="min-w-0 font-mono text-small [overflow-wrap:anywhere]">{name}</span>
      {library ? (
        <Link to="/libraries/$owner/$repo" params={{ owner, repo }} className={action}>
          <BookOpen aria-hidden="true" />
          {t.open} {about}
        </Link>
      ) : (
        <Link to="/libraries/new" onClick={() => onAdd(url, isPrivate)} className={action}>
          <Plus aria-hidden="true" />
          {t.add} {about}
        </Link>
      )}
    </li>
  );
}

/** The app on one account: what it reads there, and the page on GitHub that changes it. */
function OnAccount({
  installation,
  named,
  onAdd,
}: {
  installation: Installation;
  /** Say whose account it is: the app is on more than one. */
  named: boolean;
  onAdd: (url: string, isPrivate: boolean) => void;
}) {
  const t = useMessages(repositoryMessages).repositories;
  const [all, setAll] = useState(false);
  const { account, page, every_repository, suspended, total, repositories } = installation;
  const shown = all ? repositories : repositories.slice(0, REPOSITORIES_SHOWN);
  const unlisted = total - repositories.length;
  const title = named ? t.titleOf(account, total) : t.title(total);
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-body font-medium">{suspended ? t.paused : title}</h4>
        <InstallLink href={page} label={t.change} className={gitHubButton} />
      </div>
      <p className="mt-1 max-w-[68ch] text-small text-muted-foreground">
        {suspended ? t.pausedHint : every_repository ? t.every(account) : t.changeHint}
      </p>
      {shown.length > 0 && (
        <ul
          aria-label={title}
          className="mt-3 divide-y divide-rule rounded-md border border-border bg-background"
        >
          {shown.map((repository) => (
            <Row key={repository.name} repository={repository} onAdd={onAdd} />
          ))}
        </ul>
      )}
      {repositories.length > REPOSITORIES_SHOWN && (
        <Button
          variant="ghost"
          size="sm"
          className="mt-2"
          aria-expanded={all}
          onClick={() => setAll(!all)}
        >
          {all ? t.fewer : t.showAll(repositories.length)}
        </Button>
      )}
      {all && unlisted > 0 && (
        <p className="mt-2 text-small text-muted-foreground">{t.unlisted(unlisted)}</p>
      )}
    </div>
  );
}

/**
 * The repositories an app reads, as GitHub has them now: each is a library already or can be made
 * one from here. Which ones the app reads is changed on GitHub only, one click away.
 */
export function RepositoriesOfApp({
  app,
  twin,
  onAdd,
}: {
  app: GitHubApp;
  /** Another app belongs to the same account. */
  twin: boolean;
  /** A repository is about to be added as a library: its address. */
  onAdd: (url: string, isPrivate: boolean) => void;
}) {
  const language = useLanguage();
  const t = repositoryMessages[language].repositories;
  const { data, error } = useAppRepositories(app.client_id);
  if (!data) {
    if (error) return <p className="text-body">{explainApp(error, language)}</p>;
    return <Skeleton className="h-16 w-full" aria-label={t.loading} />;
  }
  if (data.lost) {
    return (
      <p className="max-w-[68ch] text-body text-destructive-ink">
        {data.lost === "gone" ? t.gone : t.refused}
      </p>
    );
  }
  if (data.installations.length === 0) {
    return (
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-body font-medium">{t.nowhere}</h4>
          <InstallLink href={data.install_page} label={t.install} className={gitHubButton} />
        </div>
        <p className="mt-1 max-w-[68ch] text-small text-muted-foreground">
          {twin && app.owner ? t.twin(app.owner) : t.nowhereHint}
        </p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-5">
      {data.installations.map((installation) => (
        <OnAccount
          key={installation.account}
          installation={installation}
          named={data.installations.length > 1}
          onAdd={onAdd}
        />
      ))}
    </div>
  );
}
