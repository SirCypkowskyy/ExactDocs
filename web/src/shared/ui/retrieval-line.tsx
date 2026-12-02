import { Fragment } from "react";
import type { components } from "@/shared/lib/api-schema";
import { useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { messages } from "./messages";

type Retrieval = components["schemas"]["RetrievalOut"];

/**
 * How a search ran, in one line: the mode that answered (and the one chosen, when a cheaper one
 * answered, with the server's reason code), who chose it, and the steps with their models. The
 * search pages and the playground show this same line (#730).
 */
export function RetrievalLine({
  retrieval,
  className,
}: {
  retrieval: Retrieval;
  className?: string;
}) {
  const t = useMessages(messages).retrieval;
  return (
    <p className={cn("text-small text-muted-foreground", className)}>
      {t.label}: <span className="font-mono text-foreground">{retrieval.mode}</span>
      {retrieval.wanted && (
        <> {t.insteadOf(<span className="font-mono">{retrieval.wanted}</span>)}</>
      )}
      {retrieval.fallback_reason && (
        <>
          {" "}
          (<span className="font-mono">{retrieval.fallback_reason}</span>)
        </>
      )}
      {" · "}
      {t.source[retrieval.source]}
      {" · "}
      {retrieval.steps.map(({ step, model }, i) => (
        <Fragment key={step}>
          {i > 0 && " → "}
          {t.steps[step]}
          {model && (
            <>
              {" "}
              (<span className="font-mono">{model}</span>)
            </>
          )}
        </Fragment>
      ))}
    </p>
  );
}
