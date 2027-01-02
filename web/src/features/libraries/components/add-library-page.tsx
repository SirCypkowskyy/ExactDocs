import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useLanguage } from "@/shared/lib/i18n";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { FormAlert } from "@/shared/ui/form-alert";
import { importJobQueryOptions } from "../api/add-library";
import { ADD_ALERT_ID } from "../constants";
import { useAddForm } from "../hooks/use-add-form";
import { addMessages } from "../messages/add";
import type { AddedLibrary } from "../model/add-library";
import { type ConnectInPlace, connectFor } from "../model/connect-app";
import { keepAddress } from "../model/kept-address";
import { AddressStep } from "./add/address-step";
import { CheckedFields } from "./add/checked-fields";
import { AddFrame, FormActions } from "./add/frame";
import { AddedNotice } from "./add-library-link";
import type { AddPhase } from "./add-steps";
import { ImportProgress } from "./import-progress";
import { ExtraVersions } from "./preview/older-versions";

/** The same query the progress screen polls: one request, shared. */
function useAddPhase(added: AddedLibrary | undefined, checked: boolean): AddPhase {
  const jobState = useQuery({
    ...importJobQueryOptions(added?.job_id ?? ""),
    enabled: Boolean(added),
  }).data?.state;
  if (!added) return checked ? "choose" : "check";
  if (jobState === "succeeded") return "done";
  return jobState === "failed" || jobState === "cancelled" ? jobState : "import";
}

/** The add form. */
export function AddLibraryPage({
  operator = false,
  connectApp,
  picker,
}: {
  /** An instance admin, who may use the instance's GitHub Apps. */
  operator?: boolean;
  /** Connects an app right in the form, for when none can read the repository. */
  connectApp?: (props: ConnectInPlace) => ReactNode;
  /** Offers known repositories beside the address box; each is private or not. */
  picker?: ((onPick: (url: string, isPrivate: boolean) => void) => ReactNode) | undefined;
}) {
  const language = useLanguage();
  const t = addMessages[language];
  const heading = usePageTitle(t.title);
  const form = useAddForm(language, operator);
  const { added, addedEarlier, problem, url, errors, taken, install, access, checked } = form;
  const { edit, accessChanged, clear, focusAfterRender, preview, older, submit, reset } = form;
  const phase = useAddPhase(added, Boolean(checked));

  return (
    <AddFrame phase={phase} added={Boolean(added)} heading={heading}>
      {added ? (
        <ImportProgress added={added} onAddAnother={reset}>
          <ExtraVersions
            extras={older.extras}
            libraryId={added.library_id}
            onRetry={(tag) => void older.retry(tag)}
          />
        </ImportProgress>
      ) : (
        <form onSubmit={submit} noValidate className="flex flex-col gap-6">
          {/* One child of the form's gap: each message brings its own space below. */}
          <div>
            <AddedNotice added={addedEarlier} />
            <FormAlert id={ADD_ALERT_ID} {...problem} />
          </div>
          <AddressStep
            url={url}
            error={errors.url}
            taken={errors.url ? taken : undefined}
            alertId={problem?.message ? ADD_ALERT_ID : undefined}
            access={access}
            accessError={errors.credential}
            install={install}
            connect={connectApp?.({
              ...connectFor(url, access.place),
              onLeave: () => keepAddress(url, true),
              onConnected: () => {
                accessChanged(false);
                focusAfterRender(() => document.getElementById("credential"));
              },
            })}
            picker={checked ? undefined : picker?.(form.pick)}
            checked={checked}
            onEdit={edit}
            onAccessChanged={accessChanged}
          />

          {checked && (
            <CheckedFields
              checked={checked}
              errors={errors}
              clear={clear}
              focusAfterRender={focusAfterRender}
              preview={preview}
              libraryId={form.libraryId}
              choice={form.choice}
              typedRef={form.typedRef}
              onUnavailable={form.unavailable}
              advanced={form.advanced}
              include={form.include}
              exclude={form.exclude}
              rules={form.rules}
              showRuleErrors={form.showRuleErrors}
            />
          )}

          <FormActions
            pending={form.pending}
            checked={Boolean(checked)}
            waiting={access.open && access.needsApp}
          />
        </form>
      )}
    </AddFrame>
  );
}
