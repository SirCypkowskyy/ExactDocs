import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import { useLanguage } from "@/shared/lib/i18n";
import { filledRules, lines, type TagRuleDraft } from "@/shared/lib/path-selection";
import { type RefChoice, refToSend } from "@/shared/lib/refs";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { usePageTitle } from "@/shared/lib/use-page-title";
import { FormAlert } from "@/shared/ui/form-alert";
import { addLibrary, checkRepository, importJobQueryOptions } from "../api/add-library";
import { librariesKeys } from "../api/libraries-query";
import { ADD_ALERT_ID, FIELD_FOCUS } from "../constants";
import { useOlderVersions, usePreview } from "../hooks/use-preview";
import { usePrivateAccess } from "../hooks/use-private-access";
import { addMessages } from "../messages/add";
import {
  type AddedLibrary,
  type AddField,
  type AddProblem,
  explainAddError,
  explainCheckError,
  validateForm,
  validateUrl,
} from "../model/add-library";
import { AddressStep } from "./add/address-step";
import { CheckedFields } from "./add/checked-fields";
import { AddFrame, FormActions } from "./add/frame";
import { AddedNotice } from "./add-library-link";
import type { AddPhase } from "./add-steps";
import { ImportProgress } from "./import-progress";
import { ExtraVersions } from "./preview/older-versions";

/** Focus goes to the first mistake, in the order the form reads. */
function firstMistake(form: { id?: string | undefined; paths?: string | undefined }) {
  const target =
    (form.id && "library-id") ||
    (form.paths && "include") ||
    document.querySelector<HTMLElement>("[data-rules] [aria-invalid=true]")?.id ||
    "add-rule";
  return document.getElementById(target);
}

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

export function AddLibraryPage() {
  const queryClient = useQueryClient();
  const language = useLanguage();
  const t = addMessages[language];
  const heading = usePageTitle(t.title);
  const focusAfterRender = useFocusAfterRender();
  const [url, setUrl] = useState("");
  const access = usePrivateAccess();
  const { checked, setChecked } = access;
  const [libraryId, setLibraryId] = useState("");
  const [choice, setChoice] = useState<RefChoice>({ kind: "default" });
  const [typedRef, setTypedRef] = useState("");
  const [include, setInclude] = useState("");
  const [exclude, setExclude] = useState("");
  const [rules, setRules] = useState<TagRuleDraft[]>([]);
  const [advanced, setAdvanced] = useState(false);
  const [errors, setErrors] = useState<{ [K in AddField]?: string | undefined }>({});
  const [showRuleErrors, setShowRuleErrors] = useState(false);
  const [problem, setProblem] = useState<AddProblem>();
  /** The library holding the ID the checked address proposes; shown only with the address's error. */
  const [taken, setTaken] = useState<string>();
  const [pending, setPending] = useState(false);
  const [added, setAdded] = useState<AddedLibrary>();
  /** An add that succeeded after the form was edited: confirmed without taking the form away. */
  const [addedEarlier, setAddedEarlier] = useState<AddedLibrary>();
  const current = useRef(url);
  // Only the latest request may advance the form or release the lock.
  const run = useRef(0);
  const busy = useRef(false);

  function fail(p: AddProblem) {
    setTaken(p.field === "url" ? p.library : undefined);
    if (p.field) {
      const field = p.field;
      setErrors({ [field]: p.message });
      setProblem(undefined);
      if (field === "paths" || field === "tags") setAdvanced(true);
      if (field === "credential") access.setOpen(true);
      // In the commit that shows the field (or opens its details), never a frame later.
      focusAfterRender(
        () =>
          (field === "ref" && document.getElementById("ref-typed")) ||
          document.getElementById(FIELD_FOCUS[field]),
      );
    } else {
      setErrors({});
      setProblem(p);
      // It shows above the form: on a phone that is off screen from the button at its end.
      focusAfterRender(() => {
        document.getElementById(ADD_ALERT_ID)?.scrollIntoView({ block: "center" });
        return null;
      });
    }
  }

  // A preview never blocks an add; it shares the form's place for refusals.
  const preview = usePreview({
    onFail: fail,
    onStart: () => {
      setErrors({});
      setProblem(undefined);
    },
    onPrefill: (inc, exc) => {
      setInclude(inc);
      setExclude(exc);
      setAdvanced(true);
    },
  });
  const older = useOlderVersions();

  const unavailable = useCallback(() => setChoice({ kind: "other" }), []);
  const clear = (field: AddField) => setErrors((e) => ({ ...e, [field]: undefined }));

  /** Whatever was in flight is about the old address or credential now. */
  function cancelRun() {
    run.current++;
    busy.current = false;
    setPending(false);
  }

  /** A different repository, or another way in: start the form over from the check. */
  function startOver() {
    setChecked(undefined);
    setChoice({ kind: "default" });
    setTypedRef("");
    setProblem(undefined);
    setErrors({});
    setShowRuleErrors(false);
    preview.forget();
  }

  function edit(value: string) {
    setUrl(value);
    current.current = value;
    cancelRun();
    setErrors((e) => ({ ...e, url: undefined, credential: undefined }));
    if (checked && value.trim() !== checked.url) startOver();
  }

  /** Another token, key or none: what was checked no longer says how to get in. */
  function accessChanged(restart: boolean) {
    cancelRun();
    clear("credential");
    if (restart) startOver();
  }

  async function check() {
    const invalid = validateUrl(url, language);
    if (invalid) return fail({ field: "url", message: invalid });
    const sent = access.toSend(url);
    if (sent.error) return fail({ field: "credential", message: sent.error });
    const target = url.trim();
    const mine = ++run.current;
    busy.current = true;
    setErrors({});
    setProblem(undefined);
    setPending(true);
    try {
      const result = await checkRepository(target, sent.credential);
      if (run.current !== mine) return;
      setChecked({ ...result, url: target, credential: sent.credential });
      setLibraryId(result.library_id);
    } catch (error) {
      if (run.current === mine) fail(explainCheckError(error, sent.credential?.kind, language));
    } finally {
      if (run.current === mine) {
        busy.current = false;
        setPending(false);
      }
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy.current) return;
    if (!checked) return check();

    const form = validateForm({ libraryId, include, exclude, rules }, language);
    if (!form.ok) {
      setProblem(undefined);
      setShowRuleErrors(true);
      setErrors({ id: form.id, paths: form.paths });
      if (form.paths || form.badRule) setAdvanced(true);
      focusAfterRender(() => firstMistake(form));
      return;
    }

    const mine = ++run.current;
    busy.current = true;
    setErrors({});
    setProblem(undefined);
    setPending(true);
    const ref = refToSend(choice, typedRef);
    const sent = checked.credential;
    try {
      const result = await addLibrary({
        url: checked.url,
        library_id: libraryId.trim(),
        ...(ref && { ref }),
        include_paths: lines(include),
        exclude_paths: lines(exclude),
        tag_rules: filledRules(rules).map((r) => ({
          pattern: r.pattern.trim(),
          tag: r.tag.trim(),
        })),
        ...(sent && { credential: sent }),
      });
      // Only the list and the newest-job feed; the progress screen owns the job's own query.
      void queryClient.invalidateQueries({ queryKey: librariesKeys.list() });
      void queryClient.invalidateQueries({ queryKey: librariesKeys.latestJobs() });
      // The server stores this secret encrypted now. Keep any replacement the user typed.
      if (sent) access.forget(sent);
      if (run.current === mine) {
        setAdded(result);
        toast.success(t.added.toast(result.library_id), {
          description: t.added.description(result.ref),
        });
        const tags = preview.chosen([ref, result.ref]);
        if (tags.length) void older.queue(result.library_id, tags);
      } else setAddedEarlier(result);
    } catch (error) {
      if (run.current === mine) {
        fail(explainAddError(error, ref, checked.credential?.kind, language));
      }
    } finally {
      if (run.current === mine) {
        busy.current = false;
        setPending(false);
      }
    }
  }

  const phase = useAddPhase(added, Boolean(checked));

  function reset() {
    setUrl("");
    current.current = "";
    access.reset();
    setChoice({ kind: "default" });
    setTypedRef("");
    setInclude("");
    setExclude("");
    setRules([]);
    setAdvanced(false);
    setErrors({});
    setShowRuleErrors(false);
    setAdded(undefined);
    setAddedEarlier(undefined);
    older.clear();
    preview.forget();
    focusAfterRender(() => document.getElementById("url"));
  }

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
              libraryId={[libraryId, setLibraryId]}
              choice={[choice, setChoice]}
              typedRef={[typedRef, setTypedRef]}
              onUnavailable={unavailable}
              advanced={[advanced, setAdvanced]}
              include={[include, setInclude]}
              exclude={[exclude, setExclude]}
              rules={[rules, setRules]}
              showRuleErrors={showRuleErrors}
            />
          )}

          <FormActions pending={pending} checked={Boolean(checked)} />
        </form>
      )}
    </AddFrame>
  );
}
