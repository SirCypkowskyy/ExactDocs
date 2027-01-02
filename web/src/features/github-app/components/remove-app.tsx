import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { refreshGitHubApps } from "@/shared/lib/github-app/queries";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { Button } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { type GitHubApp, removeApp } from "../api/github-app";
import { useKnownGone } from "../hooks/use-app-repositories";
import { messages } from "../messages";
import { explainApp } from "../model/app";
import { leftoverOf } from "../model/app-list";

/** Opens the `RemoveDialog` of an app. */
export function RemoveButton({ app, onClick }: { app: GitHubApp; onClick: () => void }) {
  const t = useMessages(messages).app;
  return (
    <Button variant="destructive" onClick={onClick}>
      <Trash2 aria-hidden="true" data-icon-motion="warn" />
      {t.remove} <span className="sr-only">{app.name ?? app.client_id}</span>
    </Button>
  );
}

/**
 * Forget an app, behind a warning that says how many libraries lose their way in. The same dialog
 * then offers to delete it on GitHub too. It opens as it is mounted, beside the list and not in
 * it: the app leaves the list between the two steps.
 */
export function RemoveDialog({ app, onRemoved }: { app: GitHubApp; onRemoved: () => void }) {
  const language = useLanguage();
  const t = messages[language];
  const [open, setOpen] = useState(true);
  const removed = useRef(false);
  const gone = useKnownGone(app.client_id);
  const leftover = gone ? null : leftoverOf(app);
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => removeApp(app.client_id),
    onSuccess: () => {
      removed.current = true;
      if (leftover) return;
      setOpen(false);
      toast.success(t.remove.removed);
    },
    onSettled: () => void refreshGitHubApps(queryClient),
  });
  const name = app.name ?? app.client_id;
  const next = remove.isSuccess ? leftover : null;
  const step = next
    ? {
        title: t.leftover.title(name),
        description: next.organization
          ? t.leftover.organization(next.owner)
          : t.leftover.person(next.owner),
        cancelLabel: common[language].close,
        confirmLabel: t.leftover.button,
        confirmHref: next.page,
        onConfirm: () => setOpen(false),
      }
    : {
        title: t.remove.title(name),
        description: (
          <span className="font-medium text-foreground">
            {app.libraries > 0 ? t.remove.losing(app.libraries) : t.remove.none}
          </span>
        ),
        confirmLabel: t.remove.button,
        onConfirm: () => remove.mutate(),
      };
  return (
    <ConfirmDialog
      {...step}
      open={open}
      onOpenChange={setOpen}
      // The second step is read out: it takes the place of the first without a new dialog.
      title={<span aria-live="polite">{step.title}</span>}
      pending={remove.isPending}
      error={remove.isError ? explainApp(remove.error, language) : undefined}
      cause={remove.error}
      // The button goes with the app, so the page moves the focus, once the dialog lets go of it.
      onCloseAutoFocus={(event) => {
        if (!removed.current) return;
        event.preventDefault();
        onRemoved();
      }}
    >
      {!next && (
        <p className="mt-1.5">
          {t.remove.body} {!gone && (leftover ? t.remove.next : t.remove.stays)}
        </p>
      )}
    </ConfirmDialog>
  );
}
