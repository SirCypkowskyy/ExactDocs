import { type ReactNode, useEffect, useRef, useState } from "react";
import { usePreferences } from "@/shared/lib/preferences";
import { highlighted } from "./highlighter";
import { type Budget, inTurn } from "./limits";
import "./syntax.css";
import { tokensOf } from "./tokens";

/**
 * `code` in a `<code>`, coloured when the browser is idle and its grammar has loaded. Until then the
 * same text is in one colour. It stays so when it is too long, takes too long, is past the `budget`
 * or in no known language, and for a person who turned syntax colours off.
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
  const colours = usePreferences().prefs.code_colours;
  /** The code the budget already paid for: turning the colours off and on again is free. */
  const paid = useRef<string>(undefined);
  useEffect(() => {
    if (!(colours && language)) return;
    if (budget && paid.current !== code && !budget.take(code.length)) return;
    paid.current = code;
    let live = true;
    inTurn(async () => {
      if (!live) return;
      const markup = await highlighted(code, language);
      if (live && markup) setMarked({ code, nodes: tokensOf(markup) });
    }).catch(() => {}); // the plain text stays
    return () => {
      live = false;
    };
  }, [code, language, budget, colours]);
  // The keys make a new element for the colours: React puts many nodes into one that is already
  // there far more slowly.
  return colours && marked?.code === code ? (
    <code key="colours">{marked.nodes}</code>
  ) : (
    <code key="plain">{code.replace(/\n$/, "")}</code>
  );
}
