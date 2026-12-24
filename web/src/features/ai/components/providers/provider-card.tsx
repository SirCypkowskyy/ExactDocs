import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, KeyRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { card } from "@/shared/config/recipes";
import { type AiProvider, aiProvidersQueryOptions } from "@/shared/lib/ai-queries";
import { useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { checkProvider } from "../../api/ai";
import { messages } from "../../messages";
import {
  checkWords,
  explainAiError,
  keyWords,
  type ModelChecks,
  originWords,
} from "../../model/ai";
import { stateMessages } from "../states/messages";
import { ErrorLine } from "../states/problems";

export function ProviderCard({ provider: p }: { provider: AiProvider }) {
  const t = useMessages(messages);
  const words = useMessages(stateMessages).check;
  const language = useLanguage();
  const queryClient = useQueryClient();
  // Kept apart from the mutation: the last results stay on screen while a new check runs.
  const [results, setResults] = useState<ModelChecks>();
  const check = useMutation({
    mutationFn: () => checkProvider(p.name),
    onSuccess: (result) => {
      setResults(result);
      const failed = result.checks.filter((c) => c.status !== "ok").length;
      if (failed === 0) toast.success(t.providers.allPassed(p.name));
      else toast.error(t.providers.someFailed(p.name, failed, result.checks.length));
    },
    onError: (error) => {
      setResults(undefined);
      toast.error(`${words.failed(p.name)} ${explainAiError(error, language)}`);
    },
    // A check calls the profile as it is now: show the profiles as they are now too.
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: aiProvidersQueryOptions().queryKey }),
  });
  return (
    <li className={cn(card, "p-4")}>
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
            <h3 className="font-mono text-body font-semibold [overflow-wrap:anywhere]">{p.name}</h3>
            <Badge>{p.kind}</Badge>
            <Badge tone={p.key === "none" ? "neutral" : "positive"}>
              <KeyRound aria-hidden="true" className="size-3" />
              {keyWords(p, language)}
            </Badge>
          </div>
          <p className="mt-1.5 text-small text-muted-foreground">{originWords(p, language)}</p>
          {p.base_url && (
            <p className="mt-1 font-mono text-small [overflow-wrap:anywhere]">{p.base_url}</p>
          )}
          <p className="mt-1.5 text-body">
            {p.roles.length > 0
              ? t.providers.usedFor(p.roles.map((r) => t.roles[r]).join(", "))
              : t.providers.unused}
          </p>
          {p.unsupported && <ErrorLine className="mt-1.5">{p.unsupported}</ErrorLine>}
        </div>
        <Button
          variant="outline"
          aria-label={t.providers.checkLabel(p.name)}
          pending={check.isPending}
          onClick={() => !check.isPending && check.mutate()}
        >
          <CircleCheck aria-hidden="true" data-icon-motion="pop" />
          {t.providers.check}
        </Button>
      </div>
      <div
        role="status"
        aria-label={t.providers.checkStatus(p.name)}
        className="mt-3 text-body empty:hidden"
      >
        {/* The status region announces it already: no second live region inside. */}
        {check.isPending && (
          <p className="pending-in mb-2 text-muted-foreground">{words.running(p.name)}</p>
        )}
        {check.isError && (
          <ErrorLine cause={check.error}>
            {words.failed(p.name)} {explainAiError(check.error, language)}
          </ErrorLine>
        )}
        {results && (
          <ul
            className={cn(
              "row-in flex flex-col gap-1.5 border-t border-rule pt-3",
              check.isPending && "refreshing",
            )}
          >
            {results.checks.map((c) => (
              <li key={`${c.role}-${c.model}`} className="flex items-start gap-2">
                {c.status === "ok" ? (
                  <CircleCheck
                    aria-hidden="true"
                    data-icon-motion="draw"
                    className="mt-0.5 size-4 shrink-0 text-positive"
                  />
                ) : (
                  <CircleAlert
                    aria-hidden="true"
                    data-icon-motion="alert"
                    className="mt-0.5 size-4 shrink-0 text-destructive"
                  />
                )}
                <span className="[overflow-wrap:anywhere]">
                  <span className="font-medium">
                    {c.role ? t.roles[c.role] : t.providers.model} {c.model}:
                  </span>{" "}
                  {c.status === "ok" ? t.providers.ok : t.providers.failed}
                  {checkWords(c, language)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}
