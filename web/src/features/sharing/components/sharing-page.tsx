import { type UseQueryResult, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowRightLeft, Lock, ScrollText, Trash2, UserPlus } from "lucide-react";
import { type ReactNode, useRef, useState } from "react";
import { toast } from "sonner";
import { HttpError } from "@/shared/lib/http";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { ruleGrant, ruleSource } from "@/shared/lib/role-rules";
import { usePageTitle } from "@/shared/lib/use-page-title";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/shared/ui/breadcrumb";
import { Button, buttonVariants } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { type RowAction, restoreRowFocus } from "@/shared/ui/data-table/row-actions";
import { DataTableSkeleton, TableError, TableMessage } from "@/shared/ui/data-table/states";
import { FormAlert } from "@/shared/ui/form-alert";
import { LibraryMark } from "@/shared/ui/library-mark";
import { Page, PageHeader, Section } from "@/shared/ui/page";
import { Skeleton } from "@/shared/ui/skeleton";
import { OutOfDate } from "@/shared/ui/states/load-failed";
import { putGrant, revokeGrant, sharingKey, sharingSummaryQueryOptions } from "../api/grants";
import { ROLE_ICONS } from "../constants";
import { messages } from "../messages";
import {
  explainSharingError,
  type Grant,
  type GrantedRole,
  type GrantList,
  givableRoles,
  grantKey,
} from "../model/grant";
import { GrantsTable } from "./grants-table";
import { ShareDialog } from "./share-dialog";
import { TransferDialog } from "./transfer-dialog";

interface Props {
  owner: string;
  repo: string;
  /** The library's ID (`/owner/repo`), title and `logo` (its version), for the header. */
  libraryId: string;
  title?: string | undefined;
  logo?: string | null | undefined;
}

/** Who may read, change and manage one library; its admins share it, its creator hands it over. */
export function SharingPage({ owner, repo, libraryId, title, logo }: Props) {
  const t = useMessages(messages);
  const c = useMessages(common);
  const language = useLanguage();
  const heading = usePageTitle(t.page.documentTitle(title || libraryId));
  const queryClient = useQueryClient();
  const summary = useQuery(sharingSummaryQueryOptions(owner, repo));
  const caller = summary.data?.caller_role;
  const [sharing, setSharing] = useState(false);
  const [transferring, setTransferring] = useState(false);
  const [removing, setRemoving] = useState<Grant>();
  const [announcement, setAnnouncement] = useState("");
  // Once a grant is gone its row is too: focus goes to the heading instead of the row's menu.
  const removed = useRef(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: sharingKey(owner, repo) });
  const say = (text: string) => {
    setAnnouncement(text);
    toast.success(text);
  };

  const change = useMutation({
    mutationFn: ({ grant, role }: { grant: Grant; role: GrantedRole }) =>
      putGrant(owner, repo, { kind: grant.kind, subject: grant.subject, role }),
    onSuccess: (_, { grant, role }) => say(t.done.nowRole(grant, role)),
    onSettled: refresh,
  });
  const onRole = (grant: Grant, role: GrantedRole) => {
    if (!change.isPending) change.mutate({ grant, role });
  };

  const remove = useMutation({
    mutationFn: (g: Grant) => revokeGrant(owner, repo, g.kind, g.subject),
    onSuccess: (_, grant) => {
      removed.current = true;
      setRemoving(undefined);
      void refresh();
      say(t.done.noAccess(grant));
    },
  });

  const shareButton = (
    <Button onClick={() => setSharing(true)}>
      <UserPlus aria-hidden="true" data-icon-motion="pop" />
      {t.page.share}
    </Button>
  );

  // One list for each row's kebab and its context menu: another role, removal, the hand-over.
  const rowActions = (grant: Grant): RowAction<Grant>[] => {
    if (!caller) return [];
    if (grant.role === "creator") {
      return caller === "creator"
        ? [
            {
              id: "transfer",
              label: t.table.transferAction,
              icon: ArrowRightLeft,
              motion: "forward",
              onSelect: () => setTransferring(true),
            },
          ]
        : [];
    }
    if (grant.role === "admin" && caller !== "creator") return [];
    return [
      // One change at a time: the menus offer no other role until the last one is stored.
      ...givableRoles(caller)
        .filter((role) => role !== grant.role && !change.isPending)
        .map(
          (role): RowAction<Grant> => ({
            id: `role-${role}`,
            label: t.table.changeTo(role),
            icon: ROLE_ICONS[role].icon,
            motion: ROLE_ICONS[role].motion,
            onSelect: (g) => onRole(g, role),
          }),
        ),
      {
        id: "remove",
        label: t.table.removeAction,
        icon: Trash2,
        motion: "warn",
        destructive: true,
        group: true,
        onSelect: setRemoving,
      },
    ];
  };

  return (
    <Page>
      <PageHeader
        headingRef={heading}
        mark={<LibraryMark id={libraryId} logo={logo} size="lg" />}
        title={t.page.title}
        description={summary.data ? <Owner creator={summary.data.creator} /> : t.page.description}
        actions={
          caller && (
            <>
              <Link
                to="/libraries/$owner/$repo/access-log"
                params={{ owner, repo }}
                className={buttonVariants({ variant: "ghost" })}
              >
                <ScrollText aria-hidden="true" />
                {t.page.accessLog}
              </Link>
              {caller === "creator" && (
                <Button variant="outline" onClick={() => setTransferring(true)}>
                  <ArrowRightLeft aria-hidden="true" data-icon-motion="forward" />
                  {t.page.transfer}
                </Button>
              )}
              {shareButton}
            </>
          )
        }
        above={<SharingBreadcrumb owner={owner} repo={repo} libraryId={libraryId} />}
      />
      <p role="status" className="sr-only">
        {announcement}
      </p>

      <FormAlert
        id="role-alert"
        message={
          change.isError
            ? t.done.roleFailed(change.variables.grant, explainSharingError(change.error, language))
            : undefined
        }
      />
      <GrantsBody summary={summary} shareAction={shareButton}>
        {(callerRole) => (
          <GrantsTable
            owner={owner}
            repo={repo}
            caller={callerRole}
            changing={
              change.isPending
                ? { key: grantKey(change.variables.grant), role: change.variables.role }
                : undefined
            }
            onRole={onRole}
            rowActions={rowActions}
            shareAction={shareButton}
          />
        )}
      </GrantsBody>

      {summary.data?.rules?.length ? (
        <Section
          id="sharing-rules"
          title={t.rules.title}
          description={t.rules.description}
          className="mt-8"
        >
          <ul aria-label={t.rules.label} className="flex flex-col divide-y divide-border">
            {summary.data.rules.map((rule) => (
              <li key={rule.id} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
                <span className="font-mono text-mono [overflow-wrap:anywhere]">
                  {ruleSource(rule, language)}
                </span>
                <span className="text-muted-foreground">{ruleGrant(rule, language)}</span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      {caller && (
        <ShareDialog
          owner={owner}
          repo={repo}
          libraryId={libraryId}
          caller={caller}
          open={sharing}
          onOpenChange={setSharing}
          onShared={(kind, subject, role) => {
            void refresh();
            say(t.done.nowRole({ kind, subject }, role));
          }}
        />
      )}
      {caller === "creator" && (
        <TransferDialog
          owner={owner}
          repo={repo}
          libraryId={libraryId}
          open={transferring}
          onOpenChange={setTransferring}
          onTransferred={(username) => {
            void refresh();
            say(t.done.nowCreator(username, libraryId));
          }}
        />
      )}
      <ConfirmDialog
        open={removing !== undefined}
        onOpenChange={(open) => {
          if (!open) {
            remove.reset();
            setRemoving(undefined);
          }
        }}
        title={t.remove.title(removing)}
        description={
          <>
            {removing && t.remove.loses(removing, removing.role)}
            {t.remove.description}
          </>
        }
        confirmLabel={c.remove}
        pending={remove.isPending}
        error={remove.isError ? explainSharingError(remove.error, language) : undefined}
        onConfirm={() => {
          if (removing && !remove.isPending) remove.mutate(removing);
        }}
        onCloseAutoFocus={(event) => {
          if (removed.current) {
            removed.current = false;
            event.preventDefault();
            heading.current?.focus();
            return;
          }
          restoreRowFocus(event);
        }}
      />
    </Page>
  );
}

/** The grants in each of their states: loading, refused, failed, never shared, or the table. */
function GrantsBody({
  summary,
  shareAction,
  children,
}: {
  summary: UseQueryResult<GrantList>;
  shareAction: ReactNode;
  children: (caller: GrantList["caller_role"]) => ReactNode;
}) {
  const t = useMessages(messages);
  const language = useLanguage();
  if (summary.isPending) return <GrantsSkeleton />;
  if (summary.error instanceof HttpError && summary.error.status === 403) {
    return (
      <TableMessage icon={Lock} title={t.page.adminsOnlyTitle}>
        {t.page.adminsOnly}
      </TableMessage>
    );
  }
  if (summary.isLoadingError) {
    return (
      <TableError
        message={`${t.table.loadFailed} ${explainSharingError(summary.error, language)}`}
        onRetry={summary.refetch}
      />
    );
  }
  return (
    <>
      <OutOfDate query={summary} />
      {summary.data.total === 0 ? (
        <TableMessage icon={UserPlus} title={t.page.emptyTitle} action={shareAction}>
          {t.page.empty}
        </TableMessage>
      ) : (
        children(summary.data.caller_role)
      )}
    </>
  );
}

function SharingBreadcrumb({ owner, repo, libraryId }: Omit<Props, "title" | "logo">) {
  const t = useMessages(messages);
  return (
    <Breadcrumb>
      <BreadcrumbList>
        <BreadcrumbItem>
          <BreadcrumbLink asChild>
            <Link to="/">{t.page.libraries}</Link>
          </BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator />
        <BreadcrumbItem>
          <BreadcrumbLink asChild className="font-mono text-small">
            <Link to="/libraries/$owner/$repo" params={{ owner, repo }}>
              {libraryId}
            </Link>
          </BreadcrumbLink>
        </BreadcrumbItem>
        <BreadcrumbSeparator />
        <BreadcrumbItem>
          <BreadcrumbPage>{t.page.title}</BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  );
}

function Owner({ creator }: { creator: string | null }) {
  const t = useMessages(messages);
  if (creator === null) return <>{t.page.noCreator}</>;
  return <>{t.page.createdBy(<span className="font-medium text-foreground">{creator}</span>)}</>;
}

/** The grants table as it will stand: the toolbar, then rows of who, kind and role. */
function GrantsSkeleton() {
  const t = useMessages(messages);
  return (
    <div aria-busy="true" className="pending-in">
      <p role="status" className="sr-only">
        {t.page.loading}
      </p>
      <DataTableSkeleton
        columns={[
          { id: "subject", header: t.table.who, shape: "avatar" },
          { id: "kind", header: t.table.kind, shape: "pill" },
          { id: "role", header: t.table.role, shape: "pill" },
        ]}
        filters={2}
        rows={4}
      />
    </div>
  );
}

/** The sharing page while its library loads (the route's `pendingComponent`). */
export function SharingSkeleton({ owner, repo }: { owner: string; repo: string }) {
  const t = useMessages(messages);
  return (
    <Page aria-busy="true" className="pending-in">
      <PageHeader
        mark={<Skeleton className="size-9 rounded-md" />}
        title={t.page.title}
        description={t.page.description}
        above={<SharingBreadcrumb owner={owner} repo={repo} libraryId={`/${owner}/${repo}`} />}
      />
      <GrantsSkeleton />
    </Page>
  );
}
