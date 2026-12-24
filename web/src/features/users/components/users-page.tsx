import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { KeyRound, Plus, ScrollText, UserCheck, Users, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { Button } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { DataTable } from "@/shared/ui/data-table/data-table";
import { DataTablePagination } from "@/shared/ui/data-table/pagination";
import { type RowAction, restoreRowFocus } from "@/shared/ui/data-table/row-actions";
import { DataTableToolbar } from "@/shared/ui/data-table/toolbar";
import { useDataTable } from "@/shared/ui/data-table/use-data-table";
import { FormAlert } from "@/shared/ui/form-alert";
import { Page, PageHeader } from "@/shared/ui/page";
import { roleRulesQueryOptions } from "../api/role-rules-query";
import { setUserDisabled, usersSource } from "../api/users-query";
import { USERS_TABLE, usersKey } from "../constants";
import { usersHelp } from "../help";
import { messages } from "../messages";
import { parseUsersView } from "../model/list-view";
import { explainUserError, type User } from "../model/user";
import { CreateUserDialog } from "./create-user-dialog";
import { ResetPasswordDialog } from "./reset-password-dialog";
import { columnsOf, type ProviderNames } from "./table/columns";
import { filtersOf } from "./table/filters";
import { UsersViews } from "./users-views";

/*
 * The operator's users page (blocks-map §2.3, Users): every account in DataTable v2, numbered
 * pages sorted and filtered by the server, the view in the URL; create, reset a password, disable
 * (behind a confirmation) or enable, from the row's menu or its context menu.
 */

/** A configured sign-in provider, as `GET /session` lists it: its name and what people call it. */
interface SignInProvider {
  name: string;
  display_name: string;
}

const NO_PROVIDERS: readonly SignInProvider[] = [];

/**
 * The operator's users page: list, create, disable or enable, and reset a password. `providers`
 * are the configured sign-in providers (from `GET /session`): the sign-in filter offers them.
 */
export function UsersPage({
  currentUserId,
  providers = NO_PROVIDERS,
}: {
  currentUserId: string;
  providers?: readonly SignInProvider[] | undefined;
}) {
  const view = parseUsersView(useSearch({ strict: false }) as Record<string, unknown>);
  const language = useLanguage();
  const m = useMessages(messages);
  const t = m.page;
  const heading = usePageTitle(t.title);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const names: ProviderNames = useMemo(
    () => new Map(providers.map((p) => [p.name, p.display_name])),
    [providers],
  );
  const pickedKey = (view.provider ?? []).join(",");
  // The rules each account matches come as IDs; their words come from the rules list.
  const rules = useQuery(roleRulesQueryOptions()).data;
  const columns = useMemo(
    () => columnsOf(m, currentUserId, names, rules, language),
    [m, currentUserId, names, rules, language],
  );
  const filters = useMemo(
    () => filtersOf(m, names, pickedKey ? pickedKey.split(",") : []),
    [m, names, pickedKey],
  );
  const source = usersSource(view);
  const model = useDataTable({
    config: USERS_TABLE,
    search: view,
    columns,
    getRowId: (user) => user.id,
    filters,
    source,
  });
  const [creating, setCreating] = useState(false);
  const [disabling, setDisabling] = useState<User>();
  const [resetting, setResetting] = useState<User>();
  const [announcement, setAnnouncement] = useState("");

  const toggle = useMutation({
    mutationFn: ({ user, disabled }: { user: User; disabled: boolean }) =>
      setUserDisabled(user.id, disabled),
    onSettled: () => queryClient.invalidateQueries({ queryKey: usersKey }),
    onSuccess: (user) => {
      setDisabling(undefined);
      setAnnouncement(user.disabled ? t.disabled(user.username) : t.enabled(user.username));
      toast.success(user.disabled ? t.disabledToast(user.username) : t.enabledToast(user.username));
    },
    onError: (error, { user, disabled }) => {
      // The disable dialog shows its own error; an enable has no dialog, so it speaks here.
      if (!disabled) toast.error(t.enableFailed(user.username, explainUserError(error, language)));
    },
  });

  const actions = (user: User): RowAction<User>[] => {
    const you = user.id === currentUserId;
    return [
      // Where the account shows up elsewhere: its tokens, and the access changes it made.
      {
        id: "tokens",
        label: m.actions.tokens,
        icon: KeyRound,
        motion: "tilt",
        onSelect: () => void navigate({ to: "/users/tokens", search: { owner: user.id } }),
      },
      {
        id: "access-log",
        label: m.actions.accessLog,
        icon: ScrollText,
        motion: "tilt",
        onSelect: () => void navigate({ to: "/access-log", search: { actor: user.username } }),
      },
      // A reset ends every session of the account, the operator's own included. An account of
      // an identity provider has no password to reset.
      ...(!you && !user.provider
        ? [
            {
              id: "reset",
              label: m.actions.reset,
              icon: KeyRound,
              motion: "tilt" as const,
              group: true,
              onSelect: () => setResetting(user),
            },
          ]
        : []),
      ...(user.disabled
        ? [
            {
              id: "enable",
              label: m.actions.enable,
              icon: UserCheck,
              motion: "pop" as const,
              group: true,
              onSelect: () => {
                if (!toggle.isPending) toggle.mutate({ user, disabled: false });
              },
            },
          ]
        : you
          ? []
          : [
              {
                id: "disable",
                label: m.actions.disable,
                icon: UserX,
                motion: "warn" as const,
                destructive: true,
                group: true,
                onSelect: () => {
                  toggle.reset();
                  setDisabling(user);
                },
              },
            ]),
    ];
  };

  return (
    <Page>
      <PageHeader
        title={t.title}
        icon={<Users />}
        headingRef={heading}
        help={usersHelp}
        description={
          <>
            <p>
              {t.description(<code className="font-mono text-small">exactdocs user create</code>)}
            </p>
            {model.total !== undefined && (
              <p role="status" className="num mt-1">
                {t.count(model.total)}
              </p>
            )}
          </>
        }
        actions={
          <Button data-tour="users-new" onClick={() => setCreating(true)}>
            <Plus aria-hidden="true" data-icon-motion="turn" />
            {t.newUser}
          </Button>
        }
      />
      <UsersViews current="accounts" />
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {toggle.isError && !disabling && (
        <FormAlert
          id="users-alert"
          message={t.enableFailed(toggle.variables.user.username, explainUserError(toggle.error))}
          cause={toggle.error}
        />
      )}
      <div data-tour="users-table">
        <DataTableToolbar
          model={model}
          search={{ label: m.list.find, placeholder: m.list.usernamePlaceholder }}
        />
        <DataTable
          model={model}
          label={m.list.label}
          rowActions={actions}
          rowLabel={(user) => user.username}
          empty={{
            icon: Users,
            title: t.emptyTitle,
            body: t.emptyBody,
            action: (
              <Button variant="outline" onClick={() => setCreating(true)}>
                <Plus aria-hidden="true" data-icon-motion="turn" />
                {t.newUser}
              </Button>
            ),
          }}
          noMatch={{ title: m.list.noMatchTitle, body: m.list.noMatch }}
          // Why the shown page failed, in words (a non-operator is refused, 403).
          errorMessage={`${t.loadFailed} ${explainUserError(model.error, language)}`}
        />
      </div>
      <DataTablePagination model={model} />

      <CreateUserDialog
        open={creating}
        onOpenChange={setCreating}
        onCreated={(username) => {
          setAnnouncement(t.created(username));
          toast.success(t.createdToast(username), { description: t.createdHint });
        }}
      />
      <ResetPasswordDialog
        user={resetting}
        onClose={() => setResetting(undefined)}
        onReset={(user) => {
          setResetting(undefined);
          setAnnouncement(t.passwordChanged(user.username));
          toast.success(t.passwordChangedToast(user.username), {
            description: t.passwordChangedHint,
          });
        }}
      />
      <ConfirmDialog
        open={disabling !== undefined}
        onOpenChange={(open) => {
          if (!open) {
            setDisabling(undefined);
            toggle.reset();
          }
        }}
        title={t.disableTitle(disabling?.username ?? "")}
        description={t.disableDescription}
        confirmLabel={t.disable}
        icon={<UserX aria-hidden="true" data-icon-motion="warn" />}
        pending={toggle.isPending}
        error={toggle.isError && disabling ? explainUserError(toggle.error, language) : undefined}
        cause={toggle.error}
        onConfirm={() => {
          if (disabling && !toggle.isPending) toggle.mutate({ user: disabling, disabled: true });
        }}
        onCloseAutoFocus={restoreRowFocus}
      />
    </Page>
  );
}
