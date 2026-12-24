import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { card } from "@/shared/config/recipes";
import { common, useMessages } from "@/shared/lib/i18n";
import { modeWords, type RetrievalMode } from "@/shared/lib/retrieval-modes";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Field } from "@/shared/ui/field";
import { FormAlert } from "@/shared/ui/form-alert";
import { ModePicker } from "@/shared/ui/mode-picker";
import { SelectField } from "@/shared/ui/select-field";
import { type ModeRules, modeRulesQueryOptions, saveModeRule } from "../../api/modes";
import { messages } from "../../messages";
import { explainModeError } from "../../model/ai";
import { stateMessages } from "../states/messages";
import { type Draft, subjectName } from "./subject";

/** Sets the modes of one role or group; saving replaces the rule it had. */
export function RuleForm({
  draft,
  setDraft,
  modes,
  onDone,
}: {
  draft: Draft;
  setDraft: (draft: Draft) => void;
  modes: ModeRules["modes"];
  onDone: () => void;
}) {
  const t = useMessages(messages).modes;
  const c = useMessages(common);
  const words = useMessages(modeWords);
  const { save: failed } = useMessages(stateMessages);
  const queryClient = useQueryClient();
  const [missing, setMissing] = useState(false);
  const save = useMutation({
    mutationFn: saveModeRule,
    onSuccess: (rule) => {
      onDone();
      toast.success(t.saved(subjectName(rule, t)));
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: modeRulesQueryOptions().queryKey }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (save.isPending) return;
    const subject = draft.subject.trim();
    setMissing(!subject);
    if (!subject) return document.getElementById("mode-rule-subject")?.focus();
    // BM25 is always allowed: it is sent with the rest, so the stored rule says what applies.
    save.mutate({
      ...draft,
      subject,
      modes: [...new Set<RetrievalMode>(["bm25", ...draft.modes])],
    });
  }

  return (
    <form onSubmit={submit} noValidate className={cn(card, "fade-in flex flex-col gap-4 p-4")}>
      <h4 className="text-body font-semibold">{t.formTitle}</h4>
      <FormAlert
        id="mode-rule-alert"
        message={save.isError ? `${failed.rule} ${explainModeError(save.error)}` : undefined}
        cause={save.error}
      />
      <fieldset className="flex flex-col gap-1">
        <legend className="text-body font-medium">{t.ruleFor}</legend>
        <div className="flex flex-wrap gap-x-5">
          {(["group", "role"] as const).map((kind) => (
            <label key={kind} className="inline-flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="radio"
                name="mode-rule-kind"
                checked={draft.kind === kind}
                onChange={() =>
                  setDraft({ ...draft, kind, subject: kind === "role" ? "user" : "" })
                }
                className="size-4 accent-primary"
              />
              {t.kind[kind]}
            </label>
          ))}
        </div>
      </fieldset>
      {draft.kind === "role" ? (
        <SelectField
          id="mode-rule-subject"
          label={t.role}
          value={draft.subject}
          onChange={(e) => setDraft({ ...draft, subject: e.target.value })}
        >
          <option value="user">{t.roleNames.user}</option>
          <option value="admin">{t.roleNames.admin}</option>
        </SelectField>
      ) : (
        <Field
          id="mode-rule-subject"
          label={t.group}
          hint={t.groupHint}
          value={draft.subject}
          onChange={(e) => setDraft({ ...draft, subject: e.target.value })}
          error={missing && !draft.subject.trim() ? t.groupMissing : undefined}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
        />
      )}
      <ModePicker
        multiple
        legend={t.allowed}
        hint={t.allowedHint}
        modes={modes}
        value={draft.modes}
        onChange={(next) => setDraft({ ...draft, modes: next })}
        locked={{ bm25: words.alwaysAllowed }}
      />
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onDone}>
          {c.cancel}
        </Button>
        <Button type="submit" variant="outline" pending={save.isPending}>
          {t.save}
        </Button>
      </div>
    </form>
  );
}
