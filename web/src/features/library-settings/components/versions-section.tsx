import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Plus } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { Button } from "@/shared/ui/button";
import { TypedConfirmDialog } from "@/shared/ui/confirm-dialog";
import { restoreRowFocus } from "@/shared/ui/data-table/row-actions";
import { refreshLibraries, removeVersion } from "../api/settings";
import { errorMessages } from "../messages/errors";
import { pageMessages } from "../messages/page";
import { versionsMessages } from "../messages/versions";
import { explainRemove, isAlreadyGone } from "../model/explain";
import type { Problem, SettingsVersion } from "../model/settings";
import { SettingsSection } from "./settings-section";
import { AddVersionForm } from "./versions/add-version-form";
import type { Props } from "./versions/props";
import { VersionsTable } from "./versions-table";

/** The imported versions, an add form, and a typed-confirmation remove per version. */
export function VersionsSection(props: Props) {
  const { owner, repo, activity, onStart } = props;
  const language = useLanguage();
  const t = versionsMessages[language];
  const page = useMessages(pageMessages);
  const queryClient = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<SettingsVersion>();
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState<Problem>();
  const heading = useRef<HTMLHeadingElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const removedOk = useRef(false);
  const focusAfterRender = useFocusAfterRender();

  const remove = useMutation({
    mutationFn: (version: SettingsVersion) =>
      removeVersion(owner, repo, version.ref).catch((error: unknown) => {
        // Gone already (another window): the row should go either way.
        if (isAlreadyGone(error)) return undefined;
        throw error;
      }),
    onSuccess: (result, version) => {
      removedOk.current = true;
      setProblem(undefined);
      setNotice(
        result?.default_version
          ? t.removedNewDefault(version.ref, result.default_version)
          : result
            ? t.removedLast(version.ref)
            : t.alreadyRemoved(version.ref),
      );
      setRemoving(undefined);
      toast.success(t.removedToast(version.ref), {
        ...(result?.default_version && {
          description: t.newDefault(result.default_version),
        }),
      });
      refreshLibraries(queryClient);
    },
    onError: (error, version) => {
      setProblem(explainRemove(error, errorMessages[language].remove.version(version.ref)));
      refreshLibraries(queryClient);
    },
  });

  function closeAdd() {
    setAdding(false);
    // The button sits outside the card, so it is on screen in the commit that closes it.
    focusAfterRender(() => addButton.current);
  }

  return (
    <SettingsSection
      id="versions"
      title={page.sections.versions}
      description={t.description}
      headingRef={heading}
    >
      <div className="mb-4">
        <Button
          ref={addButton}
          type="button"
          variant="outline"
          aria-expanded={adding}
          aria-controls="add-version"
          onClick={() => {
            setNotice("");
            if (adding) return closeAdd();
            setAdding(true);
          }}
        >
          <Plus aria-hidden="true" data-icon-motion="turn" />
          {t.add}
        </Button>
      </div>

      <div id="add-version">
        {adding && (
          <div className="reveal mb-4 rounded-lg bg-raised p-4 sm:p-5">
            <AddVersionForm {...props} onClose={closeAdd} />
          </div>
        )}
      </div>

      <p role="status" className="min-h-5 text-body">
        {notice && activity.by === "versions" && (
          <span className="fade-in inline-flex items-start gap-1.5">
            <Check aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-route" />
            {notice}
          </span>
        )}
      </p>

      <div className="mt-2">
        <VersionsTable
          owner={owner}
          repo={repo}
          pinned={props.library.default_pinned}
          onRemove={(version) => {
            removedOk.current = false;
            remove.reset();
            setProblem(undefined);
            onStart();
            setRemoving(version);
          }}
        />
      </div>

      <TypedConfirmDialog
        open={removing !== undefined}
        onOpenChange={(open) => {
          if (!open) setRemoving(undefined);
        }}
        title={page.confirm.title(
          <span className="font-mono [overflow-wrap:anywhere]">
            {removing?.ref ?? t.versionFallback}
          </span>,
        )}
        description={<span className="text-foreground">{t.loss}</span>}
        phrase={removing?.ref ?? ""}
        initialFocus="phrase"
        confirmLabel={t.confirm}
        pending={remove.isPending}
        error={problem?.message}
        cause={problem?.cause}
        errorTone={problem?.tone}
        errorLink={problem?.link}
        onConfirm={() => removing && remove.mutate(removing)}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          // A removed row is gone: land on the heading. Otherwise back to the row's menu.
          if (removedOk.current) heading.current?.focus();
          else restoreRowFocus(event);
        }}
      >
        <p className="mt-1.5">{t.safe(removing?.is_default ? t.defaultNote : "")}</p>
      </TypedConfirmDialog>
    </SettingsSection>
  );
}
