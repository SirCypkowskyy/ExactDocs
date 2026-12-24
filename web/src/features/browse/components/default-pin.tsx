import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pin, PinOff } from "lucide-react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { HttpError } from "@/shared/lib/http";
import { common, useMessages } from "@/shared/lib/i18n";
import { failureReason } from "@/shared/ui/states/failure";
import { pinDefault, refreshDefault, unpinDefault } from "../api/default-pin";
import { PIN_ACTION } from "../constants";
import { messages } from "../messages";
import { pinChoices, type Version } from "../model/browse";
import { BusyIcon } from "./states/busy-icon";
import { LiveLine } from "./states/live-line";

interface DefaultPinProps {
  owner: string;
  repo: string;
  current: Version;
  /** The library's default is pinned by an owner (`default_pinned`). */
  pinned: boolean;
}

type Texts = (typeof messages)["en"]["versions"];

function explain(error: unknown, t: Texts): string {
  if (error instanceof HttpError && error.status === 404) return t.gone;
  if (error instanceof HttpError && error.status === 401) return t.signIn;
  return `${t.changeFailed} ${failureReason(error)}`;
}

interface PinActionProps {
  busy: boolean;
  working: boolean;
  icon: typeof Pin;
  label: ReactNode;
  hint?: string;
  onRun: () => void;
}

function PinAction({ busy, working, icon: Icon, label, hint, onRun }: PinActionProps) {
  return (
    <button
      type="button"
      aria-disabled={busy || undefined}
      aria-busy={working || undefined}
      onClick={() => !busy && onRun()}
      className={PIN_ACTION}
    >
      <BusyIcon busy={working}>
        <Icon aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
      </BusyIcon>
      <span className="min-w-0 flex-1">{label}</span>
      {hint && <span className="text-small text-muted-foreground">{hint}</span>}
    </button>
  );
}

/** Pin the shown version as the library's default, or unpin it (LIB-10). */
export function DefaultPin({ owner, repo, current, pinned }: DefaultPinProps) {
  const t = useMessages(messages).versions;
  const c = useMessages(common);
  const queryClient = useQueryClient();
  const change = useMutation({
    mutationFn: (pin: boolean) =>
      pin ? pinDefault(owner, repo, current.ref) : unpinDefault(owner, repo),
    onSuccess: (_saved, pin) => {
      refreshDefault(queryClient);
      toast.success(pin ? t.setToast : t.unpinnedToast, {
        description: pin ? current.ref : t.followsRule,
      });
    },
    onError: (error, pin) =>
      // The inline line under the buttons says the same; the toast offers the retry.
      toast.error(explain(error, t), {
        action: { label: c.retry, onClick: () => change.mutate(pin) },
      }),
  });
  const choices = pinChoices(current, pinned);
  const busy = change.isPending;
  const pinning = busy && change.variables === true;
  const unpinning = busy && change.variables === false;
  const doneLine = change.isSuccess
    ? change.variables
      ? t.setTo(current.ref)
      : t.unpinned
    : undefined;

  return (
    <div className="border-t border-border p-1">
      {choices.pin && (
        <PinAction
          busy={busy}
          working={pinning}
          icon={Pin}
          onRun={() => change.mutate(true)}
          label={t.pinAs(
            <span
              title={current.ref}
              className="inline-block max-w-40 truncate align-bottom font-mono font-medium"
            >
              {current.ref}
            </span>,
          )}
        />
      )}
      {choices.unpin && (
        <PinAction
          busy={busy}
          working={unpinning}
          icon={PinOff}
          onRun={() => change.mutate(false)}
          label={t.unpin}
          hint={t.backToAutomatic}
        />
      )}
      <LiveLine
        error={change.isError ? explain(change.error, t) : undefined}
        cause={change.error}
        notice={doneLine}
        className="px-2.5 py-1.5"
      />
    </div>
  );
}
