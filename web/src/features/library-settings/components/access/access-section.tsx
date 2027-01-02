import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, KeyRound } from "lucide-react";
import { type ReactNode, type RefObject, useRef, useState } from "react";
import { toast } from "sonner";
import { appCanTakeOver, refreshGitHubApps, useGitHubApps } from "@/shared/lib/github-app/queries";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { GitHubAppInstallLink } from "@/shared/ui/github-app/install-link";
import {
  accessQueryOptions,
  lostAccessQueryOptions,
  readWithGitHubApp,
  refreshLibraries,
} from "../../api/settings";
import { SYNC_SECTION } from "../../constants";
import { useAppAccess } from "../../hooks/use-app-access";
import { accessMessages } from "../../messages/access";
import { pageMessages } from "../../messages/page";
import { explainSwitch } from "../../model/explain";
import type { LibraryAccess, SettingsLibrary } from "../../model/settings";
import { SettingsSection } from "../settings-section";
import { AccessGate } from "./access-gate";

interface Props {
  owner: string;
  repo: string;
  library: SettingsLibrary;
  /** An instance admin: the only one who may choose the GitHub App. */
  operator: boolean;
  /** For an admin: the way back to a repository that no app reads, shown only when that is so. */
  restore: (lost: boolean) => ReactNode;
  /** Whether the last sync on this page was refused because of the app; undefined before one. */
  refused: boolean | undefined;
  onStart: () => void;
}

/**
 * The app was refused the last time, isn't installed now or is `suspended` there, or (`gone`) no connected app can read
 * the repository: say so, and where that is changed. A re-sync is due once an app reads it again.
 */
function LostAccess({
  library,
  gone,
  suspended,
  unread,
}: {
  library: string;
  gone: boolean;
  suspended: boolean;
  unread: boolean;
}) {
  const t = useMessages(accessMessages);
  return (
    <p className="mt-3 flex items-start gap-2 rounded-md bg-destructive-soft px-3 py-2.5 text-body font-medium text-destructive-ink">
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0 [overflow-wrap:anywhere]">
        {suspended ? t.suspended : gone ? t.gone : t.lost}{" "}
        <GitHubAppInstallLink library={library} />{" "}
        {!unread && (
          <a href={SYNC_SECTION} className="underline underline-offset-2">
            {t.toSync}
          </a>
        )}
      </span>
    </p>
  );
}

/**
 * The switch of a library with a stored token or key, behind a warning that it is deleted. The
 * dialog outlives the button, which goes once the library is read with the app.
 */
function SwitchToApp({
  owner,
  repo,
  offered,
  stored,
  heading,
  onStart,
}: {
  owner: string;
  repo: string;
  offered: boolean;
  /** What is stored now; null when the server can't read it any more. */
  stored: "token" | "ssh_key" | null;
  /** The section's heading: what is under it changed, so focus goes there after the switch. */
  heading: RefObject<HTMLHeadingElement | null>;
  onStart: () => void;
}) {
  const language = useLanguage();
  const t = accessMessages[language];
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const switched = useRef(false);
  const change = useMutation({
    mutationFn: () => readWithGitHubApp(owner, repo),
    onSuccess: (access) => {
      switched.current = true;
      setOpen(false);
      toast.success(t.switched, { description: t.switchedDescription });
      queryClient.setQueryData(accessQueryOptions(owner, repo).queryKey, access);
      refreshLibraries(queryClient);
      void refreshGitHubApps(queryClient); // it counts the libraries read with each
    },
  });
  const problem = change.isError ? explainSwitch(change.error, language) : undefined;
  return (
    <>
      {offered && (
        <Button
          ref={button}
          type="button"
          variant="outline"
          className="mt-4"
          onClick={() => {
            switched.current = false;
            change.reset();
            onStart();
            setOpen(true);
          }}
        >
          <KeyRound aria-hidden="true" />
          {t.switch}
        </Button>
      )}
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title={t.confirm.title}
        description={<span className="text-foreground">{t.confirm[stored ?? "unreadable"]}</span>}
        confirmLabel={t.confirm.button}
        icon={<KeyRound aria-hidden="true" />}
        pending={change.isPending}
        error={problem?.message}
        cause={problem?.cause}
        errorLink={problem?.link}
        errorInstallFor={problem?.install ? `/${owner}/${repo}` : undefined}
        onConfirm={() => change.mutate()}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          (switched.current ? heading : button).current?.focus();
        }}
      >
        <p className="mt-1.5">{t.confirm.kept}</p>
      </ConfirmDialog>
    </>
  );
}

/** The key of the words for a library's access. */
const wayOf = (access: LibraryAccess) =>
  access.private ? (access.credential ?? "unreadable") : "public";

/** What the library's repository is read with, never the secret, and the switch to the app. */
export function AccessSection({
  owner,
  repo,
  library,
  operator,
  restore,
  refused,
  onStart,
}: Props) {
  const t = useMessages(accessMessages);
  const { sections } = useMessages(pageMessages);
  const heading = useRef<HTMLHeadingElement>(null);
  const { access, byApp, gone, suspended, unread } = useAppAccess(owner, repo);
  const stored = access.data;
  const lastJob = useQuery({ ...lostAccessQueryOptions(owner, repo), enabled: byApp }).data;
  const lost = refused ?? Boolean(lastJob);
  const gitHubs = useGitHubApps(operator);
  const offered = Boolean(stored?.private && !byApp && appCanTakeOver(gitHubs, library.source_url));
  return (
    <SettingsSection
      id="access"
      title={sections.access}
      description={t.description}
      headingRef={heading}
    >
      <AccessGate access={access}>
        {stored && <p className="text-body">{t.readWith[wayOf(stored)]}</p>}
      </AccessGate>
      {byApp && operator && restore(lost)}
      {byApp && !operator && (unread || lost) && (
        <LostAccess
          library={`/${owner}/${repo}`}
          gone={gone}
          suspended={suspended}
          unread={unread}
        />
      )}
      <SwitchToApp
        owner={owner}
        repo={repo}
        offered={offered}
        stored={stored?.credential === "github_app" ? null : (stored?.credential ?? null)}
        heading={heading}
        onStart={onStart}
      />
    </SettingsSection>
  );
}
