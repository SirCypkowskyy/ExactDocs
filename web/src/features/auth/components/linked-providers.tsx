import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Link2, Unlink } from "lucide-react";
import { type RefObject, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { HttpError } from "@/shared/lib/http";
import { type Language, useLanguage, useMessages } from "@/shared/lib/i18n";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { TableError } from "@/shared/ui/data-table/states";
import { FormAlert } from "@/shared/ui/form-alert";
import { Section } from "@/shared/ui/page";
import { failureReason } from "@/shared/ui/states/failure";
import { accountProvidersQueryOptions, browser, startLink, unlink } from "../api/providers-query";
import { PROVIDERS_ALERT_ID, STALE_CODES } from "../constants";
import { useSession } from "../hooks/use-session";
import { messages } from "../messages";
import {
  type AccountProvider,
  type AccountProviders,
  explainLinkError,
  explainProviderError,
  linkedProvider,
} from "../model/providers";
import { actionId } from "./providers/element-ids";
import { ProviderRow, RowAction } from "./providers/provider-row";
import { ProvidersSkeleton } from "./providers/providers-skeleton";

/*
 * Account → Sign-in → Linked sign-in providers (#506, blocks-map §3, after integration3's rows):
 * every configured provider with its mark, whether it is linked and since when, and the one action
 * that fits. Link leaves for the provider (a full navigation) and comes back to this tab with
 * `?linked=` or `?link_error=`, which this section turns into a toast or an alert and then drops
 * from the URL. Unlink asks first. The origin of an account without a password cannot be
 * unlinked (409 `last_sign_in_method`): its button stays visible but inert, and the row says why.
 */

const providersKey = accountProvidersQueryOptions().queryKey;

type Problem = { kind: "result"; code: string } | { kind: "request"; error: unknown; name: string };

const doneIcon = <CircleCheck aria-hidden="true" data-icon-motion="draw" className="size-4" />;

/** True after a refusal that says the list on screen is out of date: read it again. */
const isStale = (error: unknown) =>
  error instanceof HttpError && error.code !== undefined && STALE_CODES.has(error.code);

/**
 * The link's result arrives once, in the URL: a success is a toast, a refusal goes to `onRefused`
 * (an alert that stays); then `onSeen` drops it from the URL so a reload does not repeat it.
 */
function useLinkResult(
  linked: string | undefined,
  linkError: string | undefined,
  onRefused: (problem: Problem) => void,
  onSeen: (() => void) | undefined,
) {
  const t = useMessages(messages).providers;
  const queryClient = useQueryClient();
  const known = useSession()?.providers;
  const handled = useRef<string>(undefined);
  useEffect(() => {
    if (!linked && !linkError) return;
    const key = `${linked ?? ""}|${linkError ?? ""}`;
    if (handled.current === key) return;
    handled.current = key;
    if (linkError) onRefused({ kind: "result", code: linkError });
    else if (linked) {
      const provider = linkedProvider(linked, known ?? []);
      toast.success(provider ? t.linkedToast(provider.display_name) : t.linkedGeneric, {
        id: `linked-${linked}`,
        ...(provider && { description: t.linkedToastHint(provider.display_name) }),
        icon: doneIcon,
      });
      void queryClient.invalidateQueries({ queryKey: providersKey });
    }
    onSeen?.();
  }, [linked, linkError, known, t, queryClient, onRefused, onSeen]);
}

export function LinkedProviders({
  linked,
  linkError,
  onLinkResultSeen,
}: {
  /** `?linked=<provider>`: a link that just finished. Not trusted to name a real provider. */
  linked?: string | undefined;
  /** `?link_error=<code>`: a link that came back refused. */
  linkError?: string | undefined;
  /** Called once the result was shown, to drop it from the URL. */
  onLinkResultSeen?: (() => void) | undefined;
}) {
  const session = useSession();
  const t = useMessages(messages).providers;
  const language = useLanguage();
  const signedIn = Boolean(session?.account);
  const query = useQuery({ ...accountProvidersQueryOptions(), enabled: signedIn });
  const [problem, setProblem] = useState<Problem>();
  const [target, setTarget] = useState<AccountProvider>();
  const list = useRef<HTMLUListElement>(null);
  const queryClient = useQueryClient();
  useLinkResult(linked, linkError, setProblem, onLinkResultSeen);

  const link = useMutation({
    mutationFn: (provider: AccountProvider) => startLink(provider.name),
    onMutate: () => setProblem(undefined),
    onSuccess: ({ redirect_url }) => browser.leaveFor(redirect_url),
    onError: (error, provider) => {
      setProblem({ kind: "request", error, name: provider.display_name });
      if (isStale(error)) void queryClient.invalidateQueries({ queryKey: providersKey });
    },
  });
  // After a successful start the browser is leaving: the button stays busy until it has.
  const linking = link.isPending || link.isSuccess ? link.variables?.name : undefined;

  const providers = query.data?.providers ?? [];
  const configured = (session?.providers?.length ?? 0) > 0 || providers.length > 0;
  if (!signedIn || !(configured || problem)) return null;

  const explained = explainProblem(problem, language);
  return (
    <Section id="providers" title={t.title} icon={<Link2 />} description={t.description}>
      <FormAlert id={PROVIDERS_ALERT_ID} {...explained} />
      {query.isPending ? (
        <ProvidersSkeleton label={t.loading} rows={session?.providers?.length || 2} />
      ) : query.isLoadingError ? (
        <TableError
          message={`${t.loadFailed} ${failureReason(query.error, language)}`}
          query={query}
        />
      ) : (
        <ul
          ref={list}
          tabIndex={-1}
          aria-label={t.list}
          className="max-w-2xl divide-y divide-border rounded-lg border border-border outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {providers.map((provider) => (
            <ProviderRow key={provider.name} provider={provider}>
              <RowAction
                provider={provider}
                linking={linking === provider.name}
                busy={linking !== undefined}
                onLink={() => link.mutate(provider)}
                onUnlink={() => setTarget(provider)}
              />
            </ProviderRow>
          ))}
        </ul>
      )}
      <UnlinkDialog target={target} onClose={() => setTarget(undefined)} list={list} />
    </Section>
  );
}

function explainProblem(problem: Problem | undefined, language: Language) {
  if (problem?.kind === "result") return explainLinkError(problem.code, language);
  if (problem) return explainProviderError(problem.error, problem.name, language);
  return undefined;
}

/** "Unlink GitHub?": Cancel first; after the unlink, focus lands on the row's new action. */
function UnlinkDialog({
  target,
  onClose,
  list,
}: {
  target: AccountProvider | undefined;
  onClose: () => void;
  list: RefObject<HTMLUListElement | null>;
}) {
  const t = useMessages(messages).providers;
  const queryClient = useQueryClient();
  const focusAfter = useRef<string>(undefined);
  const remove = useMutation({
    mutationFn: (provider: AccountProvider) => unlink(provider.name),
    onSuccess: (next: AccountProviders, provider) => {
      queryClient.setQueryData(providersKey, next);
      focusAfter.current = provider.name;
      onClose();
      toast.success(t.unlinkedToast(provider.display_name), { icon: doneIcon });
    },
    onError: (error) => {
      if (isStale(error)) void queryClient.invalidateQueries({ queryKey: providersKey });
    },
  });
  const name = target?.display_name ?? "";
  return (
    <ConfirmDialog
      open={target !== undefined}
      onOpenChange={(open) => {
        if (open) return;
        onClose();
        remove.reset();
      }}
      title={t.confirmTitle(name)}
      description={t.confirmBody(name)}
      confirmLabel={t.confirm}
      icon={<Unlink aria-hidden="true" data-icon-motion="warn" />}
      pending={remove.isPending}
      error={remove.isError ? explainProviderError(remove.error, name).message : undefined}
      cause={remove.error}
      onConfirm={() => target && remove.mutate(target)}
      onCloseAutoFocus={(event) => {
        const gone = focusAfter.current;
        if (gone === undefined) return;
        // The Unlink button is gone: land on the row's new action, else on the list.
        focusAfter.current = undefined;
        event.preventDefault();
        (document.getElementById(actionId(gone)) ?? list.current)?.focus();
      }}
    />
  );
}
