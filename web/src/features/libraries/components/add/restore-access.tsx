import { CircleAlert, RefreshCw } from "lucide-react";
import { Fragment, type ReactNode, useRef, useState } from "react";
import { appReads, useGitHubApps } from "@/shared/lib/github-app/queries";
import { useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { InstallLink } from "@/shared/ui/github-app/install-link";
import { useAppPlace } from "../../hooks/use-app-place";
import { appStepsMessages } from "../../messages/app-steps";
import type { AppPlace } from "../../model/add-library";
import { appAddress, type ConnectInPlace, connectFor } from "../../model/connect-app";
import { AppSteps } from "./app-steps";

/**
 * Whether syncs are refused although the app is installed: it lacks a permission then. An app that
 * wasn't installed at any time since the last refusal explains it.
 */
function useStuck(place: AppPlace | undefined, refusals: number): boolean {
  const [explained, setExplained] = useState(0);
  if (place?.installed === false && explained !== refusals) setExplained(refusals);
  return place?.installed === true && refusals > explained;
}

/** Why the repository can't be read; nothing once an app is installed on it, unless it is `stuck`. */
function WhatIsWrong({ place, stuck }: { place: AppPlace | undefined; stuck: boolean }) {
  const t = useMessages(appStepsMessages).restore;
  if (place?.installed && !stuck) return null;
  return (
    <p
      role={stuck ? "alert" : undefined}
      className="flex items-start gap-2 rounded-md bg-destructive-soft px-3 py-2.5 text-body font-medium text-destructive-ink"
    >
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {stuck ? t.stuck : t.lost}{" "}
        {stuck && place?.page && <InstallLink href={place.page} label={t.toGitHub} />}
      </span>
    </p>
  );
}

/**
 * For an instance admin, on the page of a library that is read with a GitHub App: nothing while an
 * app reads it. Else what is wrong, and the add form's steps back to it, right there: connect an
 * app, install it, sync. The steps stay until a sync read it (then its page starts this anew, by `key`).
 */
export function RestoreAccess({
  library,
  url: source,
  lost,
  refusals = 0,
  returned = false,
  connectApp,
  onResync,
}: {
  /** The library (`/owner/repo`). */
  library: string;
  /** The library's repository. */
  url: string;
  /** The app was refused the last time the repository was read. */
  lost: boolean;
  /** How many syncs on this page the app was refused for, since one went well. */
  refusals?: number;
  /** Back from GitHub, where an app was connected for it: a sync is left, however fast that was. */
  returned?: boolean;
  connectApp: (props: ConnectInPlace) => ReactNode;
  onResync: () => void;
}) {
  const t = useMessages(appStepsMessages).restore;
  const { place, asking } = useAppPlace(source, true, library);
  const gitHubs = useGitHubApps(true);
  const url = appAddress(source, gitHubs);
  const region = useRef<HTMLDivElement>(null);
  const broken = lost || returned || place?.installed === false;
  const [open, setOpen] = useState(broken);
  if (broken && !open) setOpen(true);
  const stuck = useStuck(place, refusals);
  if (!open) return null;
  const connect =
    place && !place.app
      ? connectApp({
          ...connectFor(url, place),
          onLeave: () => {},
          onConnected: () => region.current?.focus(),
        })
      : undefined;
  return (
    <div ref={region} tabIndex={-1} className="fade-in mt-3 flex flex-col gap-3 outline-none">
      <WhatIsWrong place={place} stuck={stuck} />
      <AppSteps
        url={url}
        read={false}
        install={false}
        place={place}
        asking={asking}
        another={appReads(gitHubs, url)}
        connect={connect && <Fragment key={url}>{connect}</Fragment>}
        last={{
          title: t.sync,
          hint: t.syncHint,
          action: (
            <Button type="button" size="sm" onClick={onResync}>
              <RefreshCw aria-hidden="true" data-icon-motion="refresh" />
              {t.syncNow}
            </Button>
          ),
        }}
      />
    </div>
  );
}
