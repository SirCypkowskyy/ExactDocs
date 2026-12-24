import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { THINKING_LEVELS } from "@/shared/config/ai-queries";
import { card } from "@/shared/config/recipes";
import { type AiRole, aiRolesQueryOptions, type ThinkingLevel } from "@/shared/lib/ai-queries";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { SelectField } from "@/shared/ui/select-field";
import { setRoleThinking } from "../../api/ai";
import { messages } from "../../messages";
import { explainAiError } from "../../model/ai";
import { stateMessages } from "../states/messages";

export function RoleList({ roles }: { roles: readonly AiRole[] }) {
  const t = useMessages(messages);
  return (
    <div>
      <dl
        className={cn(card, "grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2.5 p-4 text-body")}
      >
        {roles.map((r) => (
          <div key={r.role} className="contents">
            <dt className="font-medium">{t.roles[r.role]}</dt>
            <dd className="[overflow-wrap:anywhere]">
              {r.model ? (
                <>
                  <span className="font-mono text-small">{r.model}</span>
                  {r.source === "llm" && (
                    <span className="text-muted-foreground">{t.providers.llms}</span>
                  )}
                  {!r.profile_exists && (
                    <span className="text-destructive">{t.providers.noProfile}</span>
                  )}
                </>
              ) : (
                <span className="text-muted-foreground">{t.providers.notSet}</span>
              )}
              {r.model && (r.role === "llm" || r.role === "judge") && (
                <RoleThinking role={r} name={r.role} />
              )}
            </dd>
          </div>
        ))}
      </dl>
      {roles.some((r) => !r.model) && (
        <p className="mt-2 text-small text-muted-foreground">{t.providers.notSetHint}</p>
      )}
    </div>
  );
}

/** The thinking level of the `llm` or `judge` role: set here, unless the configuration sets it. */
function RoleThinking({ role, name }: { role: AiRole; name: "llm" | "judge" }) {
  const t = useMessages(messages);
  const language = useLanguage();
  const { save: failed } = useMessages(stateMessages);
  const queryClient = useQueryClient();
  const save = useMutation({
    // One at a time: a second choice waits for the first, so the last one stands.
    scope: { id: `thinking-${name}` },
    mutationFn: (thinking: ThinkingLevel | null) => setRoleThinking(name, thinking),
    onSuccess: (saved, thinking) => {
      queryClient.setQueryData(aiRolesQueryOptions().queryKey, (roles) =>
        roles?.map((r) => (r.role === saved.role ? saved : r)),
      );
      toast.success(
        thinking ? t.thinking.set(name, t.thinkingLevels[thinking]) : t.thinking.reset(name),
      );
      return queryClient.invalidateQueries({ queryKey: aiRolesQueryOptions().queryKey });
    },
  });
  // The choice shows at once; a refusal puts the saved level back, with the reason under it.
  const chosen = save.isPending ? save.variables : role.own_thinking;
  const inherited = role.thinking && !role.own_thinking ? t.thinkingLevels[role.thinking] : null;
  const hint = role.thinking_configured ? t.thinking.configured(name) : t.thinking.hint;
  const unsupported = role.thinking_unsupported;
  const warning = unsupported ? t.thinking.unsupported(unsupported) : undefined;
  return (
    <div className="mt-2 max-w-sm">
      <SelectField
        id={`thinking-${name}`}
        label={t.thinking.label[name]}
        value={chosen ?? ""}
        disabled={role.thinking_configured}
        hint={hint}
        error={
          save.isError ? `${failed.thinking} ${explainAiError(save.error, language)}` : warning
        }
        cause={save.error}
        onChange={(e) => save.mutate((e.target.value || null) as ThinkingLevel | null)}
      >
        <option value="">
          {inherited ? t.thinking.inherited(inherited) : t.thinking.providerDefault}
        </option>
        {THINKING_LEVELS.map((level) => (
          <option key={level} value={level}>
            {t.thinkingLevels[level]}
          </option>
        ))}
      </SelectField>
    </div>
  );
}
