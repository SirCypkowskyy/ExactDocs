import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Route } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { common, useLanguage, useMessages } from "@/shared/lib/i18n";
import { modeHelp, type RetrievalMode } from "@/shared/lib/retrieval-modes";
import { Button } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/ui/confirm-dialog";
import { ModePicker } from "@/shared/ui/mode-picker";
import { Section } from "@/shared/ui/page";
import {
  accountRetrievalQueryOptions,
  type ModeRule,
  modeRulesQueryOptions,
  removeModeRule,
  setAccountMode,
} from "../api/modes";
import { NEW_RULE } from "../constants";
import { messages } from "../messages";
import { explainModeError } from "../model/ai";
import { RuleForm } from "./modes/rule-form";
import { RuleList } from "./modes/rule-list";
import { type Draft, subjectName } from "./modes/subject";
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
        <Problem cause={own.error} onRetry={own.refetch}>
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
              save.isError ? `${words.save.accountMode} ${explainModeError(save.error)}` : undefined
            }
            cause={save.error}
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
        <Problem cause={rules.error} onRetry={rules.refetch}>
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
          remove.isError ? `${words.save.ruleRemoval} ${explainModeError(remove.error)}` : undefined
        }
        cause={remove.error}
        onConfirm={() => removing && remove.mutate(removing)}
      />
    </Section>
  );
}
