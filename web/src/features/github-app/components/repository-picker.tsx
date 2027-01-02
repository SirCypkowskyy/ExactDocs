import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Building2, Lock, UserRound } from "lucide-react";
import { useRef, useState } from "react";
import { gitHubAppsQueryOptions } from "@/shared/lib/github-app/queries";
import { useMessages } from "@/shared/lib/i18n";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/shared/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/shared/ui/popover";
import { Skeleton } from "@/shared/ui/skeleton";
import { accountGroup, quietLink } from "../constants";
import { useAccounts } from "../hooks/use-app-repositories";
import { repositoryMessages } from "../messages/repositories";
import { accountKey } from "../model/app-list";

/** The name of an account, and whose it is when GitHub said so. */
function AccountHeading({
  name,
  host,
  organization,
}: {
  name: string;
  /** Said when the accounts are on several GitHubs. */
  host: string | undefined;
  organization: boolean | null | undefined;
}) {
  const t = useMessages(repositoryMessages).picker;
  const Icon = organization ? Building2 : UserRound;
  return (
    <span className="flex items-center gap-2">
      {organization != null && <Icon aria-hidden="true" className="size-4 shrink-0" />}
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{name}</span>{" "}
      {host && <span className="shrink-0 text-small font-normal">{host}</span>}{" "}
      {organization != null && (
        <span className="shrink-0 text-small font-normal text-muted-foreground">
          {organization ? t.organization : t.personal}
        </span>
      )}
    </span>
  );
}

/**
 * A shortcut beside an address box: search what the instance's GitHub Apps read, instead of
 * pasting an address. It stays quiet, because most libraries come from elsewhere, and is not there
 * at all without an app. For instance admins: nobody else may see the list.
 */
export function RepositoryPicker({
  onPick,
}: {
  onPick: (url: string, isPrivate: boolean) => void;
}) {
  const t = useMessages(repositoryMessages).picker;
  const [open, setOpen] = useState(false);
  const picked = useRef(false);
  const { data } = useQuery(gitHubAppsQueryOptions());
  const readable = data?.apps.filter((app) => !app.unreadable) ?? [];
  /** An app is private to its owner: the account it reads is that one. */
  const kinds = new Map(
    readable.map(({ base_url, owner, organization }) => [
      base_url && owner && accountKey(new URL(base_url).host, owner),
      organization,
    ]),
  );
  const { loading, accounts } = useAccounts(
    readable.map((app) => app.client_id),
    open,
  );
  const severalHosts = new Set(accounts.map((account) => account.host)).size > 1;
  if (readable.length === 0) return null;
  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        if (next) picked.current = false;
        setOpen(next);
      }}
    >
      <PopoverTrigger
        className={`${quietLink} min-h-11 self-start text-small text-muted-foreground fine:min-h-0`}
      >
        {t.open}
      </PopoverTrigger>
      <PopoverContent
        aria-label={t.label}
        className="w-[min(28rem,calc(100vw-2rem))] p-0"
        onCloseAutoFocus={(event) => {
          // The caller has put the focus where the pick leads.
          if (picked.current) event.preventDefault();
        }}
      >
        <Command label={t.label}>
          <CommandInput placeholder={t.search} />
          <CommandList label={t.label}>
            {loading && <Skeleton className="m-1 h-16" aria-label={t.loading} />}
            {!loading && <CommandEmpty>{accounts.length ? t.none : t.empty}</CommandEmpty>}
            {accounts.map(({ name: owner, host, repositories }) => (
              <CommandGroup
                key={accountKey(host, owner)}
                className={accountGroup}
                heading={
                  <AccountHeading
                    name={owner}
                    host={severalHosts ? host : undefined}
                    organization={kinds.get(accountKey(host, owner))}
                  />
                }
              >
                {repositories.map(({ name, url, library, private: isPrivate }) => (
                  <CommandItem
                    key={url}
                    value={severalHosts ? `${name} ${host}` : name}
                    disabled={Boolean(library)}
                    className="scroll-mt-10 pl-8"
                    onSelect={() => {
                      picked.current = true;
                      setOpen(false);
                      onPick(url, isPrivate);
                    }}
                  >
                    <span className="min-w-0 flex-1 font-mono text-small [overflow-wrap:anywhere]">
                      {name.slice(name.indexOf("/") + 1)}
                    </span>{" "}
                    {library && <span className="shrink-0 text-small">{t.added}</span>}{" "}
                    {isPrivate && (
                      <Lock role="img" aria-label={t.private} className="size-3.5 shrink-0" />
                    )}
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
          <p className="border-t border-rule px-3 py-2 text-small text-muted-foreground">
            {t.missing}{" "}
            <Link to="/github-app" className={quietLink}>
              {t.manage}
            </Link>
          </p>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
