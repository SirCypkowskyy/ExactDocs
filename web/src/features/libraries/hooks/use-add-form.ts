import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { refreshGitHubApps } from "@/shared/lib/github-app/queries";
import type { Language } from "@/shared/lib/i18n";
import { filledRules, lines, type TagRuleDraft } from "@/shared/lib/path-selection";
import { type RefChoice, refToSend } from "@/shared/lib/refs";
import { useFocusAfterRender } from "@/shared/lib/use-focus-after-render";
import { addLibrary, checkRepository } from "../api/add-library";
import { librariesKeys } from "../api/libraries-query";
import { ADD_ALERT_ID, FIELD_FOCUS } from "../constants";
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
import { forgetAddress, keptAddress } from "../model/kept-address";
import { firstMistake } from "./first-mistake";
import { useWhenInstalled } from "./use-app-place";
import { useOlderVersions, usePreview } from "./use-preview";
import { usePrivateAccess } from "./use-private-access";

/**
 * The add form's fields, refusals and requests: the check, then the add. An `operator` (instance
 * admin) may have a private repository read with a GitHub App.
 */
export function useAddForm(language: Language, operator: boolean) {
  const queryClient = useQueryClient();
  const t = addMessages[language];
  const focusAfterRender = useFocusAfterRender();
  // Back from GitHub, where the app was created for this address; or chosen in an app's list.
  const [kept] = useState(keptAddress);
  useEffect(forgetAddress, []);
  const [url, setUrl] = useState(kept?.url ?? "");
  const access = usePrivateAccess(operator, Boolean(kept?.isPrivate), url);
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
  /** Installing the app fixes the credential's error; shown only with it. */
  const [install, setInstall] = useState(false);
  const [pending, setPending] = useState(false);
  const [added, setAdded] = useState<AddedLibrary>();
  /** An add that succeeded after the form was edited: confirmed without taking the form away. */
  const [addedEarlier, setAddedEarlier] = useState<AddedLibrary>();
  // Only the latest request may advance the form or release the lock.
  const run = useRef(0);
  const busy = useRef(false);

  function fail(p: AddProblem) {
    setTaken(p.field === "url" ? p.library : undefined);
    setInstall(Boolean(p.install));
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

  /** Refused by the server: GitHub may just have changed its mind about the app, so the steps ask. */
  function refused(p: AddProblem) {
    void refreshGitHubApps(queryClient);
    fail(p);
  }

  // A preview never blocks an add; it shares the form's place for refusals.
  const preview = usePreview({
    onFail: refused,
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

  // Installed since the check was refused for it: nothing is left to fix.
  useWhenInstalled(access.place, () => {
    if (!install) return;
    setErrors({ ...errors, credential: undefined });
    setInstall(false);
  });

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
    cancelRun();
    setErrors((e) => ({ ...e, url: undefined, credential: undefined }));
    if (checked && value.trim() !== checked.url) startOver();
  }

  /** A repository from a list: its address, and the way in starts over. */
  function pick(picked: string, isPrivate: boolean) {
    edit(picked);
    access.reset();
    access.setOpen(isPrivate);
    // Enter checks it from here.
    focusAfterRender(() => document.getElementById("url"));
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
    const sent = access.toSend();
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
      if (run.current === mine) {
        const offered = access.offersWays(target);
        refused(explainCheckError(error, sent.credential?.kind, language, offered));
      }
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
      if (sent?.kind === "github_app") void refreshGitHubApps(queryClient); // it counts libraries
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
        refused(explainAddError(error, ref, checked.credential?.kind, language));
      }
    } finally {
      if (run.current === mine) {
        busy.current = false;
        setPending(false);
      }
    }
  }

  function reset() {
    setUrl("");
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

  return {
    added,
    addedEarlier,
    problem,
    url,
    errors,
    taken,
    install,
    access,
    checked,
    edit,
    pick,
    accessChanged,
    clear,
    focusAfterRender,
    preview,
    older,
    libraryId: [libraryId, setLibraryId],
    choice: [choice, setChoice],
    typedRef: [typedRef, setTypedRef],
    unavailable,
    advanced: [advanced, setAdvanced],
    include: [include, setInclude],
    exclude: [exclude, setExclude],
    rules: [rules, setRules],
    showRuleErrors,
    pending,
    submit,
    reset,
  } as const;
}
