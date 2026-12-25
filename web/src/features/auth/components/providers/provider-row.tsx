import { Unlink } from "lucide-react";
import type { ReactNode } from "react";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { absoluteTime } from "@/shared/lib/time";
import { Badge } from "@/shared/ui/badge";
import { ProviderMark } from "@/shared/ui/brand-marks";
import { Button } from "@/shared/ui/button";
import { Tooltip } from "@/shared/ui/tooltip";
import { DATES } from "../../constants";
import { messages } from "../../messages";
import type { AccountProvider } from "../../model/providers";
import { actionId, reasonId } from "./element-ids";

/* One provider of the account: its mark, its state and the one action that fits. */

export function ProviderRow({
  provider,
  children,
}: {
  provider: AccountProvider;
  children: ReactNode;
}) {
  const t = useMessages(messages).providers;
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3">
      <ProviderMark icon={provider.icon} iconUrl={provider.icon_url} size="md" />
      <div className="min-w-0 flex-1 basis-48">
        <p className="flex flex-wrap items-center gap-2 text-body font-medium [overflow-wrap:anywhere]">
          {provider.display_name}
          {provider.origin && <Badge>{t.origin}</Badge>}
        </p>
        <p className="text-small text-muted-foreground">
          <Status provider={provider} />
        </p>
        {provider.linked && !provider.can_unlink && (
          <p
            id={reasonId(provider.name)}
            className="mt-1 max-w-prose text-small text-muted-foreground"
          >
            {t.cannotUnlink(provider.display_name)}
          </p>
        )}
      </div>
      {children}
    </li>
  );
}

/** The one action that fits the row: Link, Unlink, or an Unlink that says why it cannot. */
export function RowAction({
  provider,
  linking,
  busy,
  onLink,
  onUnlink,
}: {
  provider: AccountProvider;
  linking: boolean;
  busy: boolean;
  onLink: () => void;
  onUnlink: () => void;
}) {
  const t = useMessages(messages).providers;
  const name = provider.display_name;
  const id = actionId(provider.name);
  if (provider.can_link) {
    return (
      <Button
        id={id}
        variant="outline"
        size="sm"
        pending={linking}
        aria-disabled={busy && !linking ? true : undefined}
        className="max-w-full [overflow-wrap:anywhere]"
        onClick={() => !busy && onLink()}
      >
        <ProviderMark icon={provider.icon} iconUrl={provider.icon_url} />
        {t.link(name)}
      </Button>
    );
  }
  if (!provider.linked) return null;
  if (!provider.can_unlink) {
    return (
      <Tooltip label={t.cannotUnlink(name)}>
        <Button
          id={id}
          variant="destructive"
          size="sm"
          aria-label={t.unlinkName(name)}
          aria-disabled="true"
          aria-describedby={reasonId(provider.name)}
          className="cursor-not-allowed opacity-60 hover:border-destructive/40 hover:bg-background"
        >
          <Unlink aria-hidden="true" />
          {t.unlink}
        </Button>
      </Tooltip>
    );
  }
  return (
    <Button
      id={id}
      variant="destructive"
      size="sm"
      aria-label={t.unlinkName(name)}
      aria-disabled={busy ? true : undefined}
      onClick={() => !busy && onUnlink()}
    >
      <Unlink aria-hidden="true" data-icon-motion="warn" />
      {t.unlink}
    </Button>
  );
}

function Status({ provider }: { provider: AccountProvider }) {
  const t = useMessages(messages).providers;
  const language = useLanguage();
  if (!provider.configured) return t.notConfigured;
  if (!provider.linked) return t.notLinked;
  if (!provider.linked_at) return t.linked;
  return (
    <time dateTime={provider.linked_at} title={absoluteTime(provider.linked_at, language)}>
      {t.linkedSince(DATES[language].format(new Date(provider.linked_at)))}
    </time>
  );
}
