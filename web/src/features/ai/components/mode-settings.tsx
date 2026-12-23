import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Route, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { card } from "@/shared/config/recipes";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { modeHelp, modeWords, type RetrievalMode } from "@/shared/lib/retrieval-modes";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { Button, IconButton } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { Field } from "@/shared/ui/field";
import { FormAlert } from "@/shared/ui/form-alert";
import { ModePicker } from "@/shared/ui/mode-picker";
import { Section } from "@/shared/ui/page";
import { SelectField } from "@/shared/ui/select-field";
import {
  accountRetrievalQueryOptions,
  type ModeRule,
  type ModeRuleKind,
  type ModeRules,
  modeRulesQueryOptions,
  removeModeRule,
  saveModeRule,
  setAccountMode,
} from "../api/modes";
import { NEW_RULE } from "../constants";
import { messages } from "../messages";
import { explainModeError } from "../model/ai";
import { stateMessages } from "./states/messages";
import { Problem } from "./states/problems";
import { ModePickerSkeleton } from "./states/skeletons";

/**
 * Account → Search (#731): the mode this account's searches use when a call names none. It is
 * saved as it is picked, like the interface settings; a mode the account may not use, or that
 * cannot run, stays in the list with the reason.
 */
export function AccountModeSettings() {
  const t = useMessages(messages).account;
  const names = useMessages(modeHelp);
  const language = useLanguage();
  const queryClient = useQueryClient();
  const words = useMessages(stateMessages);
  const own = useQuery(accountRetrievalQueryOptions());
  const save = useMutation({
    // One at a time: a second choice waits for the first, so the last one stands.
    scope: { id: "account-mode" },
    mutationFn: (mode: RetrievalMode | "") => setAccountMode(mode || null),
    onSuccess: (data) => {
      queryClient.setQueryData(accountRetrievalQueryOptions().queryKey, data);
      toast.success(data.mode ? t.saved(names[data.mode].name) : t.cleared);
    },
  });
  return (
    <Section id="search-mode" title={t.title} icon={<Route />} description={t.description}>
      {own.isPending ? (
        <div className="max-w-2xl">
          <ModePickerSkeleton label={t.loading} legend={t.legend} />
        </div>
      ) : own.isLoadingError ? (
        <Problem onRetry={own.refetch}>
          {words.load.accountMode} {explainModeError(own.error, language)}
        </Problem>
      ) : (
        <div className="flex max-w-2xl flex-col gap-3">
          {own.data.limited && <p className="text-body text-muted-foreground">{t.limited}</p>}
          <ModePicker
            legend={t.legend}
            modes={own.data.modes}
            // The choice shows at once; a refusal puts the saved mode back, with the reason.
            value={save.isPending ? save.variables : (own.data.mode ?? "")}
            onChange={(mode) => save.mutate(mode)}
            inherit={{ label: t.inherit, hint: t.inheritHint }}
            error={
              save.isError
                ? `${words.save.accountMode} ${explainModeError(save.error, language)}`
                : undefined
            }
          />
          <p className="text-body text-muted-foreground" role="status">
            {t.effective(names[own.data.effective_mode].name)}{" "}
            {own.data.fallback_reason &&
              (own.data.fallback_reason === "mode_not_allowed"
                ? t.fellBack.mode_not_allowed
                : t.fellBack.other)}
          </p>
        </div>
      )}
    </Section>
  );
}

export type Draft = { kind: ModeRuleKind; subject: string; modes: RetrievalMode[] };

type Words = (typeof messages)["en"]["modes"];

/** A rule's role or group as people read it: a role by its name, a group as it is stored. */
const subjectName = (rule: Pick<ModeRule, "kind" | "subject">, t: Words) =>
  rule.kind === "role" && (rule.subject === "user" || rule.subject === "admin")
    ? t.roleNames[rule.subject]
    : rule.subject;

/** The rules in force; a stored one can be changed or removed, a configured one only read. */
function RuleList({
  rules,
  onEdit,
  onRemove,
}: {
  rules: readonly ModeRule[];
  onEdit: (rule: ModeRule) => void;
  onRemove: (rule: ModeRule) => void;
}) {
  const t = useMessages(messages).modes;
  const names = useMessages(modeHelp);
  if (rules.length === 0) {
    return <p className={cn(card, "p-4 text-body text-muted-foreground")}>{t.none}</p>;
  }
  return (
    <ul aria-label={t.listLabel} className={cn(card, "divide-y divide-rule px-4")}>
      {rules.map((rule) => (
        <li key={`${rule.kind}:${rule.subject}`} className="flex items-center gap-3 py-2.5">
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-body font-medium">
              <span className="text-muted-foreground">{t.kind[rule.kind]}</span>
              <span
                className={cn(
                  "[overflow-wrap:anywhere]",
                  rule.kind === "group" && "font-mono text-mono",
                )}
              >
                {subjectName(rule, t)}
              </span>
              {rule.configured && <Badge>{t.configured}</Badge>}
            </p>
            <p className="text-small text-muted-foreground">
              {rule.modes.map((mode) => names[mode].name).join(", ")}
            </p>
          </div>
          {!rule.configured && (
            <>
              <IconButton
                size="icon-sm"
                label={t.edit(subjectName(rule, t))}
                onClick={() => onEdit(rule)}
              >
                <Pencil aria-hidden="true" />
              </IconButton>
              <IconButton
                size="icon-sm"
                variant="destructive"
                label={t.remove(subjectName(rule, t))}
                onClick={() => onRemove(rule)}
              >
                <Trash2 aria-hidden="true" />
              </IconButton>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Sets the modes of one role or group; saving replaces the rule it had. */
function RuleForm({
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
  const language = useLanguage();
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
        message={
          save.isError ? `${failed.rule} ${explainModeError(save.error, language)}` : undefined
        }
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

/**
 * The AI page's retrieval modes (#731): the instance's default (read-only, it is set in the
 * configuration), which modes can run here, and the rules that say which account role and group
 * may use which mode. The configuration file's rules are listed, not changed.
 */
export function ModesSection() {
  const t = useMessages(messages).modes;
  const c = useMessages(common);
  const language = useLanguage();
  const queryClient = useQueryClient();
  const words = useMessages(stateMessages);
  const rules = useQuery(modeRulesQueryOptions());
  const [draft, setDraft] = useState<Draft>();
  const [removing, setRemoving] = useState<ModeRule>();
  const remove = useMutation({
    mutationFn: removeModeRule,
    onSuccess: (_, rule) => {
      setRemoving(undefined);
      toast.success(t.removed(subjectName(rule, t)));
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: modeRulesQueryOptions().queryKey }),
  });

  return (
    <Section id="modes" title={t.title} icon={<Route />} description={t.description}>
      {rules.isPending ? (
        <div className="grid items-start gap-8 lg:grid-cols-2">
          <ModePickerSkeleton label={t.loading} legend={t.instance} hint={t.instanceHint} />
        </div>
      ) : rules.isLoadingError ? (
        <Problem onRetry={rules.refetch}>
          {words.load.modes} {explainModeError(rules.error, language)}
        </Problem>
      ) : (
        <div className="grid items-start gap-8 lg:grid-cols-2">
          <ModePicker
            readOnly
            legend={t.instance}
            hint={t.instanceHint}
            modes={rules.data.modes}
            value={rules.data.instance_mode ?? ""}
            onChange={() => {}}
            inherit={{ label: t.best, hint: t.bestHint }}
          />
          <div className="flex min-w-0 flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-body font-medium">{t.rulesTitle}</h3>
              {!draft && (
                <Button variant="outline" size="sm" onClick={() => setDraft(NEW_RULE)}>
                  <Plus aria-hidden="true" data-icon-motion="pop" />
                  {t.add}
                </Button>
              )}
            </div>
            <p className="text-small text-muted-foreground">{t.rulesNote}</p>
            <RuleList
              rules={rules.data.rules}
              onEdit={(rule) => setDraft({ ...rule, modes: [...rule.modes] })}
              onRemove={(rule) => {
                remove.reset(); // The last refusal was about another rule.
                setRemoving(rule);
              }}
            />
            {draft && (
              <RuleForm
                draft={draft}
                setDraft={setDraft}
                modes={rules.data.modes}
                onDone={() => setDraft(undefined)}
              />
            )}
          </div>
        </div>
      )}
      <ConfirmDialog
        open={removing !== undefined}
        onOpenChange={(next) => !next && setRemoving(undefined)}
        title={removing ? t.removeTitle(subjectName(removing, t)) : ""}
        description={t.removeBody}
        confirmLabel={c.remove}
        pending={remove.isPending}
        error={
          remove.isError
            ? `${words.save.ruleRemoval} ${explainModeError(remove.error, language)}`
            : undefined
        }
        onConfirm={() => removing && remove.mutate(removing)}
      />
    </Section>
  );
}
