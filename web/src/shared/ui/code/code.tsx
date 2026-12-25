import { type ReactNode, useEffect, useState } from "react";
import { highlighted } from "./highlighter";
import { type Budget, inTurn } from "./limits";
import "./syntax.css";
import { tokensOf } from "./tokens";

/**
 * `code` in a `<code>`, coloured when the browser is idle and its grammar has loaded; until then,
 * and when it is too long, takes too long, is past the `budget` or in no known language, the same text
 * in one colour.
 */
export function Code({
  code,
  language,
  budget,
}: {
  code: string;
  language?: string | undefined;
  budget?: Budget | undefined;
}) {
  const [marked, setMarked] = useState<{ code: string; nodes: ReactNode[] }>();
  useEffect(() => {
    if (!language || (budget && !budget.take(code.length))) return;
    let live = true;
    inTurn(async () => {
      if (!live) return;
      const markup = await highlighted(code, language);
      if (live && markup) setMarked({ code, nodes: tokensOf(markup) });
    }).catch(() => {}); // the plain text stays
    return () => {
      live = false;
    };
  }, [code, language, budget]);
  // The keys make a new element for the colours: React puts many nodes into one that is already
  // there far more slowly.
  return marked?.code === code ? (
    <code key="colours">{marked.nodes}</code>
  ) : (
    <code key="plain">{code.replace(/\n$/, "")}</code>
  );
}
